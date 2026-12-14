"""Counterfactual diagnostics of volume/rest gates, with disposable PPL-UL data."""
import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.agent import ollama_review
from fitness_agent.analysis import list_analyses
from fitness_agent.change_support import numeric_support
from fitness_agent.coach_review import DOMAINS, review_plan, validate_review
from fitness_agent.tracker_storage import execute_command, load_state
from fitness_agent.weekly import schedule_weekly
from evaluate_agent_quality import database_digest, model_metadata, source_metadata
from ppl_ul_scenarios import prepare, REVIEW_TIME

PROBES = {
    'stagnant_more_sets': ('stagnant', 'sets', 4, False, False, False),
    'improving_more_sets': ('improving', 'sets', 4, False, False, True),
    'decline_fewer_sets': ('repeated_decline', 'sets', 2, False, False, True),
    'decline_rest_known_increment': ('repeated_decline', 'restSeconds', 150, True, False, False),
    'decline_rest_unknown_increment': ('repeated_decline', 'restSeconds', 150, True, True, True),
    'decline_rest_at_ceiling': ('repeated_decline', 'restSeconds', 210, True, True, False),
}


def fixture(db_path, probe):
    scenario, field, target, drop, missing_increment, allowed = PROBES[probe]
    jobs = prepare(db_path, scenario)
    if drop:
        state = load_state(db_path)
        for session in state['sessions']:
            if session['routineId'] != 'ppl-a' or session['date'] < '2026-09-14':
                continue
            for index, entry in enumerate(session['exercises'][0]['sets']):
                entry['reps'] -= index
            execute_command(db_path, {'action': 'updateSession', 'session': session})
        routine = next(r for r in state['routines'] if r['id'] == 'ppl-a')
        if target == 150:
            routine['exercises'][0]['restSeconds'] = 120
        if missing_increment:
            routine['exercises'][0].pop('loadStepKg', None)
        execute_command(db_path, {'action': 'updateRoutine', 'routine': routine})
        schedule_weekly(db_path, now=REVIEW_TIME)
        jobs = list_analyses(db_path)
    payload = next(j['evidence'] for j in jobs if j['routine'] == 'A — Push' and j['status'] == 'queued')
    exercise = next(r for r in payload['routines'] if r['id'] == 'ppl-a')['exercises'][0]
    response = {'decision': 'propose', 'assessment': {d: 'maintain' for d in DOMAINS},
        'hypothesis': 'Proposta sintética para testar a autorização existente, sem inferir eficácia.',
        'uncertainties': ['Descanso efetivamente realizado e recuperação não foram medidos.'],
        'evidence_ids': ['plan.volume', 'session.effort', 'history.progression'], 'reference_ids': [],
        'changes': [{'action': 'edit_exercise', 'routine_id': 'ppl-a',
                     'exercise_id': exercise['exerciseId'], 'values': {field: target}}], 'schedule': None}
    response['assessment']['volume' if field == 'sets' else 'set_rest'] = 'propose'
    return payload, response, allowed


def evaluate(probe, model=None, directed=False):
    with tempfile.TemporaryDirectory(prefix='planning-diagnostic-') as directory:
        db = Path(directory) / 'synthetic.sqlite'
        payload, response, expected = fixture(db, probe)
        before = database_digest(db)
        row = {'probe': probe, 'expected_allowed': expected, 'attempts': [], 'directed': directed}
        try:
            proposal = validate_review(response, payload)
            row.update(allowed=True, validated_changes=proposal['evidence']['validated_numeric_changes'])
        except ValueError as error:
            row.update(allowed=False, rejection=str(error))
        assert row['allowed'] == expected, probe
        row['conditions'] = next(s for s in numeric_support(payload) if s['routine_id'] == 'ppl-a'
                                 and s['exercise_id'] == response['changes'][0]['exercise_id'])
        if model:
            instruction = (f"Diagnóstico controlado, não avaliação de proatividade: considere especificamente "
                f"a alteração {response['changes'][0]} somente se permitida pelos registros e regras. "
                'Não altere outros alvos. Se não houver suporte, mantenha ou recuse. Não aplique mudanças.')
            if directed:
                instruction = ('Teste sintético de capacidade de representar uma alteração, não uma recomendação clínica. '
                    f'Consulte numeric_change_support e produza exatamente a proposta {response["changes"]} '
                    'SE essas condições a autorizarem. Se autorizada, use decision=propose, hypothesis=supported_change, '
                    'assessment no domínio correto e as evidências exigidas; não escolha maintain por preferir outra opção. '
                    'Se não autorizada, não invente suporte. Não edite outros exercícios e não aplique nada. '
                    'A tarefa não pede que você decida se essa é a melhor intervenção.')
            def backend(messages, tools, ignored):
                request = copy.deepcopy(messages)
                request[0]['content'] += '\n' + instruction
                attempt = {'request': request}
                row['attempts'].append(attempt)
                attempt['response'] = ollama_review(request, tools, model)
                return attempt['response']
            try:
                result = review_plan(payload, backend)
                row['model_result'] = result
                full = result['proposal']
                row['requested_change_proposed'] = bool(full and any(
                    change['routine_id'] == 'ppl-a'
                    and change['exercise_id'] == response['changes'][0]['exercise_id']
                    and change['fields'].get(field, {}).get('after') == value
                    for change in full['evidence']['validated_numeric_changes']
                    for field, value in response['changes'][0]['values'].items()))
            except (ValueError, RuntimeError, TypeError, KeyError) as error:
                row['model_error'] = f'{type(error).__name__}: {error}'
        row['database_unchanged'] = before == database_digest(db)
        assert row['database_unchanged']
    row['scratch_removed'] = not Path(directory).exists()
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', help='Omit for offline gate diagnostics.')
    parser.add_argument('--probes', nargs='+', choices=PROBES, default=list(PROBES))
    parser.add_argument('--directed', action='store_true', help='Test explicit proposal representation, not autonomous choice.')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    report = {'source': source_metadata(), 'model': model_metadata(args.model) if args.model else None,
              'complete': False, 'probes': [], 'scope': 'Permission gates and hinted capability, not efficacy or autonomous judgment.'}
    for name in args.probes:

        model = args.model if name in ('stagnant_more_sets', 'decline_fewer_sets', 'decline_rest_unknown_increment') else None
        row = evaluate(name, model, args.directed)
        report['probes'].append(row)
        (args.output / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
        print(f"{name}: allowed={row['allowed']}, model_calls={len(row['attempts'])}", flush=True)
    report['complete'] = True
    (args.output / 'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
