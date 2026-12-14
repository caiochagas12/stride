"""Propostas auditáveis: modelo seleciona opções; somente aprovação altera a ficha."""
from .equipment import same_variant
import copy
import hashlib
import json
from contextlib import closing
from .storage import connect
from .profile import load_profile
from .recording_analysis import strength_session, special_technique
from .progression import exercise_key, convention_key, compare, exposure
from .exercise_names import english_exercise_name
from .exercise_muscles import exercise_muscle
from .scientific_library import reference_snapshot_for_urls

SCHEMA = '''CREATE TABLE IF NOT EXISTS training_proposals (
 id INTEGER PRIMARY KEY, analysis_id INTEGER NOT NULL REFERENCES workout_analyses(id),
 option_key TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending'
 CHECK(status IN ('pending','approved','rejected','stale','reverted')),
 payload TEXT NOT NULL, decided_at TEXT, UNIQUE(analysis_id,option_key));'''

REST_SOURCE = 'https://pubmed.ncbi.nlm.nih.gov/28933024/'
PROGRESSION_SOURCE = 'https://pubmed.ncbi.nlm.nih.gov/11828249/'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def presented(exercise):
    result = copy.deepcopy(exercise)
    result.pop('loadReference', None)
    result['name'] = english_exercise_name(result['name'])
    result['muscle'] = exercise_muscle(result['name'], result.get('muscle', 'Other'))
    return result


def candidates(payload):
    session = strength_session(payload['session'])
    if session['date'] < payload.get('latest_recorded_date', session['date']):
        return []
    routine = next((r for r in payload['routines'] if r['id'] == session.get('routineId')
                    or exercise_key(r['name']) == exercise_key(session['routine'])), None)
    if routine is None or not payload['profile'].get('profile', {}).get('goal'):
        return []
    profile = payload['profile']['profile']
    excluded = {exercise_key(n) for n in profile.get('excluded_exercises', []) or []}
    replacements = {
        'overhead triceps extension': {'exerciseId': 'pushdown', 'name': 'Triceps pushdown',
            'muscle': 'Triceps', 'load_convention': 'Displayed machine load'},
        'leg press': {'exerciseId': 'custom-approved-smith', 'name': 'Smith Machine Squat',
            'muscle': 'Quads', 'load_convention': 'Total loaded plates (both sides, excluding bar)'},
    }
    proposals = []
    for planned in routine['exercises']:
        before = presented(planned)
        key = exercise_key(before['name'])
        patch = None
        reason = None
        sources = []
        if key in excluded:
            replacement = replacements.get(key)

            accepted = {exercise_key(n) for n in profile.get('accepted_exercises', []) or []}
            if replacement and exercise_key(replacement['name']) in accepted and exercise_key(replacement['name']) not in excluded:
                if any(exercise_key(e['name']) == exercise_key(replacement['name']) for e in routine['exercises']):
                    continue
                patch = {**replacement, 'nextTargets': None, 'loadStepKg': None}
                reason = 'O exercício está explicitamente excluído no perfil confirmado. A alternativa está explicitamente aceita. Carga não será transferida entre movimentos; calibrar na próxima sessão.'
        else:
            from .followups import awaiting_intervention
            from .intervention_options import pending_trial
            if (awaiting_intervention(payload, routine['id'], before)
                    or pending_trial(payload, routine['id'], before['exerciseId'])):
                continue
            matching = [(i, e) for i, e in enumerate(session['exercises'], 1) if same_variant(e, before)]
            if len(matching) != 1:
                continue
            position, actual = matching[0]
            if not actual['sets'] or special_technique(actual) or special_technique(before):
                continue

            if (convention_key(before['load_convention']) is None
                    or convention_key(before['load_convention']) != convention_key(actual['load_convention'])
                    or len(actual['sets']) != before['sets']):
                continue
            recent = []
            for old in payload['recent_history']:
                if old.get('routineId') != routine['id']:
                    continue
                matches = [(i, e) for i, e in enumerate(strength_session(old)['exercises'], 1) if same_variant(e, before)
                           and convention_key(e['load_convention']) == convention_key(actual['load_convention'])]
                if len(matches) == 1:
                    i, e = matches[0]
                    recent.append(exposure(old, e, i))
            recent.sort(key=lambda e: e['date'], reverse=True)
            current = exposure(session, actual, position)
            previous = recent[0] if recent else None
            comparable = previous and compare(previous, current)['same_loads_sets_and_order']
            low, high = before.get('targetRirMin'), before.get('targetRirMax')
            all_rir = all(s['rir'] is not None for s in actual['sets'])
            in_target = low is not None and high is not None and all_rir and all(low <= s['rir'] <= high for s in actual['sets'])
            step = before.get('loadStepKg')
            uniform = len({s['load_kg'] for s in actual['sets']}) == 1
            current_load = actual['sets'][0]['load_kg']
            if (comparable and in_target and uniform and step is not None and current_load > 0
                    and step <= current_load * 0.1
                    and all(s['reps'] >= before['maxReps'] for s in actual['sets'])
                    and all(s['rir'] is not None and low <= s['rir'] <= high and s['reps'] >= before['maxReps'] for s in previous['sets'])):
                patch = {'nextTargets': [{'load_kg': round(s['load_kg'] + step, 4), 'reps': before['minReps']} for s in actual['sets']]}
                reason = 'Duas exposições comparáveis atingiram o topo da faixa em todas as séries com RIR prescrito. Propor um incremento previamente informado pelo usuário e reiniciar a meta no mínimo da faixa, respeitando o RIR. O aumento não é resultado realizado nem garantia de adaptação.'
                sources = [PROGRESSION_SOURCE]
            if (patch is None and comparable and uniform and step is not None and current_load > step
                    and step <= current_load * 0.1 and low is not None
                    and any(s['reps'] < before['minReps'] for s in actual['sets'])
                    and any(s['reps'] < before['minReps'] for s in previous['sets'])
                    and all(s['rir'] is not None and s['rir'] < low for s in actual['sets'] + previous['sets'])):
                patch = {'nextTargets': [{'load_kg': round(s['load_kg'] - step, 4), 'reps': before['minReps']} for s in actual['sets']]}
                reason = 'Duas exposições comparáveis ficaram abaixo da faixa em alguma série, com RIR abaixo do alvo. Propor reduzir um incremento informado e recalibrar. Isso não diagnostica fadiga nem substitui informação sobre dor, técnica e descanso.'
            if patch is None and in_target and all(before['minReps'] <= s['reps'] <= before['maxReps'] for s in actual['sets']):

                targets = [{'load_kg': s['load_kg'], 'reps': s['reps']} for s in actual['sets']]
                index = next((i for i, s in enumerate(targets) if s['reps'] < before['maxReps']), None)
                if index is not None:
                    targets[index]['reps'] += 1
                    patch = {'nextTargets': targets}
                    reason = 'Todas as séries ficaram na faixa de repetições e no RIR previsto. Propor tentar uma repetição adicional em uma série, mantendo cargas e alvo de RIR. É uma meta, não execução nem obrigação de atingir a falha.'
                    sources = [PROGRESSION_SOURCE]

            def drops(item):
                sets = item['sets']
                return len(sets) >= 2 and len({s['load_kg'] for s in sets}) == 1 and sets[-1]['reps'] < sets[0]['reps'] and all(s['rir'] is not None and s['rir'] < low for s in sets)
            rest = before.get('restSeconds')
            if (patch is None and comparable and low is not None and type(rest) is int
                    and rest < 180 and drops(current) and drops(previous)):
                patch = {'restSeconds': min(180, rest + 30)}
                reason = 'Duas exposições com mesmas cargas, séries e posição tiveram queda de repetições dentro da sessão e RIR abaixo do alvo. Propor experimentar mais 30 s de descanso planejado e reavaliar. Descanso realmente realizado e recuperação são desconhecidos; isso não comprova fadiga nem descanso insuficiente.'
                sources = [REST_SOURCE]
        if patch is None:
            continue
        after = {**before, **patch}
        if after['name'] != before['name']:
            after.pop('equipment', None)
            after.pop('loadReference', None)
        if after.get('nextTargets') is None:
            after.pop('nextTargets', None)
        if after.get('loadStepKg') is None:
            after.pop('loadStepKg', None)
        if after == before:
            continue
        if any(d['status'] == 'rejected' and d['payload'].get('routine_id') == routine['id']
               and d['payload'].get('exercise_id') == before['exerciseId'] and d['payload']['after'] == after
               for d in payload.get('previous_decisions', [])):
            continue
        proposals.append({'option_key': 'change_' + digest([routine['id'], before['exerciseId'], patch])[:16],
            'routine_id': routine['id'], 'routine_name': routine['name'], 'exercise_id': before['exerciseId'],
            'before': before, 'after': after, 'reason': reason, 'sources': sources,
            'reference_library': reference_snapshot_for_urls(sources) if sources else None,
            'session_key': session['id'], 'profile_version': payload['profile'].get('version'),
            'evidence': {'date': session['date'], 'exercise': before['name'],
                         'sets': next((e['sets'] for e in session['exercises'] if same_variant(e, before)), []),
                         'basis': 'Regras práticas conservadoras; fontes não demonstram dose individual ótima.'}})
    from .review_presentation import proposal_justification
    for proposal in proposals:
        proposal['justification'] = proposal_justification(proposal, payload)
    return proposals


def store_proposal(db, analysis_id, proposal):
    db.execute('INSERT OR IGNORE INTO training_proposals(analysis_id,option_key,payload) VALUES (?,?,?)',
               (analysis_id, proposal['option_key'], json.dumps(proposal, ensure_ascii=False)))


def list_proposals(db_path):
    with closing(connect(db_path)) as db:
        rows = db.execute('SELECT id,analysis_id,status,payload,decided_at FROM training_proposals ORDER BY id DESC LIMIT 50').fetchall()
    return [{**dict(row), 'payload': json.loads(row['payload'])} for row in rows]


def decide(db_path, proposal_id, decision):
    if type(proposal_id) is not int or decision not in ('approve', 'reject', 'undo'):
        raise ValueError('Decisão inválida.')
    from .tracker_storage import archive, now, validate_routine
    with closing(connect(db_path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT * FROM training_proposals WHERE id=?', (proposal_id,)).fetchone()
        if not row:
            raise ValueError('Proposta não encontrada.')
        desired = {'approve': 'approved', 'reject': 'rejected', 'undo': 'reverted'}[decision]
        if row['status'] == desired:
            return
        if row['status'] != ('approved' if decision == 'undo' else 'pending'):
            raise ValueError('A proposta já foi decidida ou ficou desatualizada.')
        if decision == 'reject':
            db.execute("UPDATE training_proposals SET status='rejected',decided_at=? WHERE id=?", (now(), proposal_id))
            return
        item = json.loads(row['payload'])
        if item.get('kind') == 'plan':
            from .coach_review import apply_decision
            apply_decision(db, row, item, decision, desired, db_path)
            return
        raw = db.execute('SELECT payload FROM routines WHERE id=?', (item['routine_id'],)).fetchone()
        analysis = db.execute('SELECT status,revision,payload FROM workout_analyses WHERE id=?', (row['analysis_id'],)).fetchone()

        session = db.execute('''SELECT s.import_key FROM sessions s JOIN session_details d
            ON d.session_id=s.id WHERE d.external_id=?''', (item['session_key'],)).fetchone()
        source_revision = json.loads(analysis['payload']).get('source_revision', analysis['revision']) if analysis else None
        valid_source = (analysis and analysis['status'] == 'completed' and session
                        and session['import_key'] == source_revision
                        and load_profile(db_path)['version'] == item['profile_version'])
        newer = db.execute("SELECT 1 FROM sessions WHERE performed_on>? AND origin='real' LIMIT 1",
                           (item['evidence']['date'],)).fetchone()
        body = json.loads(analysis['payload']) if analysis else {}
        if body.get('weekly_records_signature'):
            from .weekly import source_is_current
            valid_source = valid_source and source_is_current(db, body)
        else:
            valid_source = valid_source and not newer
        routine = json.loads(raw['payload']) if raw else None
        expected = item['after'] if decision == 'undo' else item['before']
        target = next((e for e in routine['exercises'] if e['exerciseId'] == expected['exerciseId']), None) if routine else None
        if not raw or not target or presented(target) != expected or (decision == 'approve' and not valid_source):
            db.execute("UPDATE training_proposals SET status='stale',decided_at=? WHERE id=?", (now(), proposal_id))
            return
        replacement = item['before'] if decision == 'undo' else item['after']
        updated = copy.deepcopy(routine)
        index = next(i for i, e in enumerate(updated['exercises']) if e['exerciseId'] == target['exerciseId'])
        updated['exercises'][index] = replacement
        validate_routine(updated)
        archive(db, 'routine_revision', routine['id'], routine)
        db.execute('UPDATE routines SET payload=? WHERE id=?', (json.dumps(updated, ensure_ascii=False), routine['id']))
        db.execute('UPDATE training_proposals SET status=?,decided_at=? WHERE id=?', (desired, now(), proposal_id))
