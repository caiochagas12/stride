"""Observed load/repetition targets, without attributing results to a prescription."""
from .equipment import same_variant, equipment_of
import copy
from .recording_analysis import working_sets, special_technique
from datetime import date, datetime, timezone

from .progression import convention_key, exercise_key
from .weekly import BRASILIA

LIMITATION = ('Comparação somente das metas registradas de carga e repetições. '
              'Carga maior não comprova evolução nem piora. '
              'Não comprova eficácia, recuperação, técnica, descanso ou causalidade.')


def approval_time(value):
    try:
        result = datetime.fromisoformat(value)
        return result if result.tzinfo is not None else None
    except (TypeError, ValueError):
        return None


def target_key(exercise):
    return (exercise_key(exercise['name']), equipment_of(exercise), convention_key(exercise.get('load_convention')))


def approved_targets(session, decisions):
    routine_id = session.get('routineId')
    if not routine_id or session.get('origin') != 'real':
        return []
    day = date.fromisoformat(session['date'])
    ordered = sorted(decisions, key=lambda d: (
        approval_time(d.get('decided_at')) or datetime.max.replace(tzinfo=timezone.utc), d['id']), reverse=True)
    selected = {}
    plan_seen = False
    for decision in ordered:
        if decision['status'] not in ('approved', 'reverted'):
            continue
        approved = approval_time(decision.get('decided_at'))
        if approved is not None and approved.astimezone(BRASILIA).date() > day:
            continue
        proposal = decision['payload']
        if proposal.get('kind') == 'plan':
            if plan_seen:
                continue
            routine = next((r for r in proposal['after']['routines'] if r['id'] == routine_id), None)
            entries = [(e, i) for i, e in enumerate(routine['exercises'])] if routine else []
            plan_seen = True
        else:
            if plan_seen or proposal.get('routine_id') != routine_id:
                continue
            entries = [(proposal['after'], None)]
        for exercise, position in entries:
            key = target_key(exercise)
            if key not in selected:
                selected[key] = (decision, exercise, position, approved)
    return [value for value in selected.values()
            if value[0]['status'] == 'approved' and value[1].get('nextTargets')]


def evaluate_followups(session, decisions):
    results = []
    for decision, planned, position, approved in approved_targets(session, decisions):
        targets = planned['nextTargets']
        reasons = []
        matches = [(i, e) for i, e in enumerate(session['exercises'])
                   if exercise_key(e['name']) == exercise_key(planned['name'])]
        if len(matches) > 1:
            compatible = [(i, e) for i, e in matches if same_variant(e, planned)
                          and convention_key(e.get('load_convention')) == convention_key(planned.get('load_convention'))]
            if len(compatible) == 1:
                matches = compatible
        actual_position, actual = matches[0] if len(matches) == 1 else (None, None)
        if special_technique(planned) or actual is not None and special_technique(actual):
            reasons.append('special_technique_not_comparable')
        if actual is not None:
            actual = {**actual, 'sets': working_sets(actual)}
        if approved is None:
            reasons.append('approval_time_unknown')
        elif approved.astimezone(BRASILIA).date() == date.fromisoformat(session['date']):
            reasons.append('same_day_approval_timing_unknown')
        if actual is None:
            reasons.append('exercise_missing' if not matches else 'exercise_ambiguous')
        elif (convention_key(planned.get('load_convention')) is None
              or convention_key(actual.get('load_convention')) is None):
            reasons.append('load_convention_unknown')
        elif convention_key(planned['load_convention']) != convention_key(actual['load_convention']):
            reasons.append('different_load_convention')
        elif not same_variant(planned, actual):
            reasons.append('different_equipment')
        if actual is not None and len(actual['sets']) != len(targets):
            reasons.append('different_set_count')
        if actual is not None and position is not None and actual_position != position:
            reasons.append('different_exercise_order')
        observed = []
        for index, target in enumerate(targets):
            entry = actual['sets'][index] if actual is not None and index < len(actual['sets']) else None
            met = None if reasons or entry is None else entry['load_kg'] == target['load_kg'] and entry['reps'] >= target['reps']
            low, high = planned.get('targetRirMin'), planned.get('targetRirMax')
            effort = ('unknown' if reasons or entry is None or entry['rir'] is None or low is None or high is None
                      else 'met' if low <= entry['rir'] <= high else 'not_met')
            observed.append({'set': index + 1, 'target': copy.deepcopy(target),
                             'actual': copy.deepcopy(entry), 'load_reps_met': met, 'effort_status': effort})
        flags = [item['load_reps_met'] for item in observed]
        status = 'inconclusive' if reasons else 'achieved' if all(flags) else 'not_achieved'
        if status == 'not_achieved':
            if any(item['actual']['load_kg'] != item['target']['load_kg'] for item in observed):
                reasons.append('different_load')
            if any(item['actual']['reps'] < item['target']['reps'] for item in observed):
                reasons.append('repetitions_below_target')
        result = {'proposal_id': decision['id'], 'routine_id': session['routineId'],
                  'exercise': planned['name'], 'equipment': equipment_of(planned),
                  'load_convention': planned.get('load_convention', 'Não informada'), 'scope': 'load_and_reps', 'status': status,
                  'reason_codes': reasons, 'approved_at': decision.get('decided_at'),
                  'session_date': session['date'], 'sets': observed,
                  'actual_rir': [s['rir'] for s in actual['sets']] if actual else [],
                  'limitation': LIMITATION}
        if not reasons or status == 'not_achieved':
            result['targets_met_by_set'] = flags
        results.append(result)
    return results


def intervention_summary(sessions, decisions, start_date, end_date):
    """Summarize active approved load/repetition targets within an inclusive window."""
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if start > end:
        raise ValueError('O início deve ser anterior ou igual ao fim do período.')
    routine_ids = set()
    for decision in decisions:
        proposal = decision['payload']
        if proposal.get('kind') == 'plan':
            routine_ids.update(r['id'] for r in proposal['after']['routines'])
        elif proposal.get('routine_id'):
            routine_ids.add(proposal['routine_id'])
    active = {}
    for routine_id in sorted(routine_ids):
        scope = {'routineId': routine_id, 'origin': 'real', 'date': end_date}
        for decision, exercise, _, approved in approved_targets(scope, decisions):
            key = (decision['id'], routine_id, target_key(exercise))
            active[key] = {
                'proposal_id': decision['id'], 'routine_id': routine_id, 'exercise': exercise['name'],
                'equipment': equipment_of(exercise), 'load_convention': exercise.get('load_convention', 'Não informada'),
                'approved_at': decision.get('decided_at'),
                'goal_at_approval': decision['payload'].get('justification', {}).get('goal', {}).get('text'),
                'targets': copy.deepcopy(exercise['nextTargets']),
                'target_rir': {'min': exercise.get('targetRirMin'), 'max': exercise.get('targetRirMax')},
                'approval_timing_known': approved is not None, 'observations': [],
            }
    for session in sorted(sessions, key=lambda s: (s['date'], s['id'])):
        if session.get('origin') != 'real' or not start_date <= session['date'] <= end_date:
            continue
        for observation in evaluate_followups(session, decisions):
            key = (observation['proposal_id'], observation['routine_id'],
                   target_key({**observation, 'name': observation['exercise']}))
            if key in active:
                active[key]['observations'].append({'session_id': session['id'], **observation})
    for item in active.values():
        observations = item['observations']
        comparable = [o for o in observations if o['status'] != 'inconclusive']
        days = sorted({o['session_date'] for o in comparable})
        if not item['approval_timing_known'] or observations and not comparable:
            status = 'inconclusive'
        elif not observations:
            status = 'awaiting_execution'
        elif len(days) == 1:
            status = 'one_recorded_date'
        else:
            status = 'multiple_recorded_dates'
        item.update(status=status, comparable_dates=days,
                    achieved_sessions=sum(o['status'] == 'achieved' for o in comparable),
                    different_sessions=sum(o['status'] == 'not_achieved' for o in comparable),
                    inconclusive_sessions=sum(o['status'] == 'inconclusive' for o in observations))
        target_dates = sorted({o['session_date'] for o in comparable if 'different_load' not in o['reason_codes']})
        reasons = {reason for o in observations for reason in o['reason_codes']}
        question = next((text for reason, text in (
            ('same_day_approval_timing_unknown', 'Este treino aconteceu antes ou depois da aprovação desta meta?'),
            ('load_convention_unknown', 'A carga registrada é por lado, total ou por halter?'),
            ('different_equipment', 'O equipamento registrado foi o mesmo da meta aprovada?'),
            ('different_set_count', 'Todas as séries de trabalho deste exercício foram registradas?'),
        ) if reason in reasons), None)
        if not observations:
            execution = 'not_recorded'
        elif not comparable:
            execution = 'inconclusive'
        elif 'different_load' in reasons:
            execution = 'different_recorded_load'
        elif any(o['status'] == 'not_achieved' for o in comparable):
            execution = 'repetitions_below_target'
        else:
            execution = 'target_recorded'
        ready = len(target_dates) >= 2
        if ready:
            question = None
        item.update(execution_assessment=execution, question=question,
                    reassessment={'status': ('ready_for_record_review' if ready else
                        'needs_context' if status == 'inconclusive' else
                        'awaiting_execution' if not target_dates else 'awaiting_another_date'),
                        'target_load_dates': target_dates, 'required_distinct_dates': 2,
                        'next_step': ('Revisar os registros, sem atribuir causalidade à intervenção.' if ready else
                            'Registrar execuções comparáveis da meta aprovada em duas datas distintas; esclarecer lacunas quando possível.'),
                        'policy': 'Critério conservador do programa para reavaliar uma nova mudança numérica, não prova de eficácia.'})
        item['recorded_session_count'] = len(observations)
        item['omitted_observations'] = max(0, len(observations) - 4)
        item['observations'] = observations[-4:]
    return {'start_date': start_date, 'end_date': end_date, 'origin': 'real',
            'scope': 'active_approved_load_and_reps', 'interventions': list(active.values()),
            'limitation': LIMITATION + ' Uma data isolada não estabelece tendência. Ausência de registro não comprova que o treino não ocorreu.'}


def intervention_report(db_path, start_date, end_date, origin='real', *, profile=None):
    from contextlib import closing
    import json
    from .storage import connect, validate_origin
    from .tracker_storage import read_state
    validate_origin(db_path, origin)
    if origin != 'real':
        return {'start_date': start_date, 'end_date': end_date, 'origin': origin,
                'interventions': [], 'limitation': 'Consultas simuladas não acessam aprovações pessoais.'}
    with closing(connect(db_path)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='training_proposals'").fetchone():
            return intervention_summary([], [], start_date, end_date)
        decisions = [{**dict(row), 'payload': json.loads(row['payload'])} for row in db.execute(
            "SELECT id,status,payload,decided_at FROM training_proposals WHERE status IN ('approved','reverted')")]
        sessions = read_state(db, migrate_legacy=False)['sessions']
    summary = intervention_summary(sessions, decisions, start_date, end_date)
    from .coaching_context import goal_evidence
    from .profile import load_profile
    from .nutrition import report
    from .progression import progress_from_sessions
    eligible = [s for s in sessions if start_date <= s['date'] <= end_date]
    names = sorted({e['name'] for s in eligible for e in s['exercises']})
    summary['goal_tracking'] = goal_evidence(profile if profile is not None else load_profile(db_path), report(db_path, reference=date.fromisoformat(end_date)),
        [progress_from_sessions(eligible, name) for name in names], start_date=start_date)
    return summary


def awaiting_intervention(payload, routine_id, exercise):
    for item in payload.get('interventions', {}).get('interventions', []):
        if item['routine_id'] != routine_id or item['reassessment']['status'] == 'ready_for_record_review':
            continue
        if 'equipment' not in item or 'load_convention' not in item:
            if exercise_key(item['exercise']) == exercise_key(exercise['name']):
                return True
        elif target_key({**item, 'name': item['exercise']}) == target_key(exercise):
            return True
    return False


def intervention_assessments(payload):
    return [{'proposal_id': item['proposal_id'], 'routine_id': item['routine_id'], 'exercise': item['exercise'],
             'equipment': equipment_of({**item, 'name': item['exercise']}),
             'load_convention': item.get('load_convention', 'Não informada'),
             'execution_status': item['execution_assessment'], 'reassessment_status': item['reassessment']['status']}
            for item in payload.get('interventions', {}).get('interventions', [])]


def intervention_text(report):
    labels = {'awaiting_execution': 'aguardando registro de execução',
              'inconclusive': 'comparação inconclusiva',
              'one_recorded_date': 'uma data comparável registrada; ainda sem tendência',
              'multiple_recorded_dates': 'múltiplas datas comparáveis registradas; efeito causal não demonstrado'}
    period = (f"até {report['end_date']}" if report['start_date'] == '0001-01-01' else
              f"{report['start_date']} a {report['end_date']} (inclusive)")
    lines = [f'Acompanhamento de metas aprovadas: {period}.']
    if report.get('goal_tracking'):
        from .coaching_context import goal_evidence_text
        lines.append(goal_evidence_text(report['goal_tracking']))
    if not report['interventions']:
        lines.append('Nenhuma meta aprovada ativa de carga e repetições disponível neste recorte.')
    for item in report['interventions']:
        targets = ' / '.join(f"{s['load_kg']:g} kg × {s['reps']} reps" for s in item['targets'])
        lines.append(f"Proposta #{item['proposal_id']} · {item['exercise']} · {labels[item['status']]}. Meta: {targets}.")
        lines.append('Objetivo preservado na aprovação: ' + (item['goal_at_approval'] or 'não registrado neste retrato antigo') + '.')
        lines.append(f"Datas comparáveis: {len(item['comparable_dates'])}. Execuções com carga/reps atingidas: "
                     f"{item['achieved_sessions']}; diferentes: {item['different_sessions']}; inconclusivas: {item['inconclusive_sessions']}.")
        lines.append(item['reassessment']['next_step'])
        if item['omitted_observations']:
            lines.append(f"Exibindo as quatro execuções mais recentes de {item['recorded_session_count']}; totais usam todo o recorte.")
        if item['question']:
            lines.append('Para esclarecer: ' + item['question'])
        for observed in item['observations']:
            actual = ' / '.join('sem série correspondente' if s['actual'] is None else
                f"{s['actual']['load_kg']:g} kg × {s['actual']['reps']} reps; RIR "
                + ('não informado' if s['actual']['rir'] is None else f"{s['actual']['rir']:g}") for s in observed['sets'])
            lines.append(f"{observed['session_date']} · sessão {observed['session_id']}: {actual}. "
                         f"Comparação: {observed['status']}; motivos: {', '.join(observed['reason_codes']) or 'sem divergência de carga/reps'}.")
    lines.append(report['limitation'])
    return '\n'.join(lines)
