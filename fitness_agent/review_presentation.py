"""Apresentação dos registros: números e datas não vêm do texto do modelo."""
from .equipment import same_variant


def maintenance_notes(payload):
    """Explica limites de progressão a partir do snapshot, sem inventar razões do modelo."""
    from .change_support import exercise_observations
    result = []
    for routine in payload['routines']:
        if routine['id'] != payload['session'].get('routineId'):
            continue
        for planned in routine['exercises']:
            pair = exercise_observations(payload, routine, planned)
            if pair is None:
                continue
            current = pair['current']
            if any(option.get('routine_id') == routine['id'] and option.get('exercise_id') == planned['exerciseId']
                   and (option['after']['name'] != planned['name'] or option['after'].get('nextTargets')
                        and [s['load_kg'] for s in option['after']['nextTargets']]
                        != [s['load_kg'] for s in current['sets']]) for option in payload.get('proposals', [])):
                continue
            sets = current['sets']
            low, high = planned.get('targetRirMin'), planned.get('targetRirMax')
            unknown = sum(s['rir'] is None for s in sets)
            if unknown:
                status = 'insufficient_data'
                text = f'RIR is missing in {unknown} working sets. These records do not establish whether a load change is appropriate.'
            elif not pair['comparable']:
                status = 'insufficient_data'
                text = 'Two comparable exposures are not available. Keep the recorded load as a reference, not a newly approved target.'
            elif (low is not None and high is not None
                  and all(low <= s['rir'] <= high and s['reps'] >= planned['minReps'] for s in sets)
                  and any(s['reps'] < planned['maxReps'] for s in sets)):
                status = 'maintain'
                reps = ', '.join(str(s['reps']) for s in sets)
                text = (f'Recorded reps: {reps}; prescribed range: {planned["minReps"]}–{planned["maxReps"]}. '
                        'Not all sets reached the upper end. There is no support for increasing load yet; '
                        'keep the current load as a reference and reassess after the next comparable session.')
            else:
                status = 'insufficient_data'
                text = ('No verified load change is available from these records. Check the prescribed reps, RIR and '
                        'available load increment before deciding; this does not confirm that the current prescription is optimal.')
            result.append({'exercise': planned['name'], 'routine_id': routine['id'],
                           'status': status, 'text': text, 'source': 'program_recorded_facts',
                           'dates': [entry['date'] for entry in (pair['previous'], current) if entry],
                           'load_convention': current['load_convention']})
    return result


def recorded_facts(payload, evidence_ids=()):
    from .coach_review import history_coverage
    coverage = history_coverage(payload)
    session = payload['session']
    def quantity(value, singular, plural):
        return f'{value} {singular if value == 1 else plural}'
    result = [
        {'id': 'session.totals', 'text': (
            f"Sessão de {session['date']}: {quantity(payload['working_sets'], 'série', 'séries')} e "
            f"{quantity(payload['total_reps'], 'repetição registrada', 'repetições registradas')}.")},
        {'id': 'history.coverage', 'text': (
            f"Histórico consultado: {quantity(coverage['sessions'], 'sessão', 'sessões')} de {coverage['first_date']} a {coverage['last_date']}, "
            f"{quantity(coverage['elapsed_days'], 'dia decorrido', 'dias decorridos')} e "
            f"{quantity(coverage['recorded_sets'], 'série registrada', 'séries registradas')}. "
            'Conclusão das sessões não confirmada.')},
        {'id': 'session.effort', 'text': (
            f"RIR 0: {quantity(payload['rir_counts'].get('0', 0), 'série', 'séries')}. "
            f"RIR não informado: {quantity(payload['rir_counts'].get('unknown', 0), 'série', 'séries')}. "
            'RIR não é somado entre séries.')},
    ]
    selected = set(evidence_ids)
    if payload.get('interventions', {}).get('interventions'):
        from .followups import intervention_text
        result.append({'id': 'history.interventions', 'text': intervention_text(payload['interventions'])})
    if payload.get('goal_tracking'):
        from .coaching_context import goal_evidence_text
        result.append({'id': 'profile.goal_tracking', 'text': goal_evidence_text(payload['goal_tracking'])})
    profile = payload['profile']['profile']
    for key, field, label in [('profile.goal', 'goal', 'Objetivo confirmado'),
                              ('profile.exclusions', 'excluded_exercises', 'Exercícios excluídos'),
                              ('profile.availability', 'available_days', 'Dias disponíveis por semana')]:
        value = profile.get(field)
        if key in selected and value is not None:
            text = ', '.join(value) if isinstance(value, list) else str(value)
            result.append({'id': key, 'text': f"{label}: {text.rstrip('.')}" + '.'})
    if 'history.progression' in selected:
        for progression in payload.get('progression', []):
            for group in progression['groups']:
                for exposure in group['exposures'][-2:]:
                    sets = ' / '.join(
                        f"{s['load_kg']:g} kg × {s['reps']} reps, RIR {format(s['rir'], 'g') if s['rir'] is not None else 'não informado'}"
                        for s in exposure['sets'])
                    result.append({'id': 'history.progression', 'text': (
                        f"{progression['exercise']} em {exposure['date']} ({exposure['load_convention']}): {sets}.")})
                if group['comparisons']:
                    last = group['comparisons'][-1]
                    delta = last['reps_delta_at_same_recorded_work']
                    result.append({'id': 'history.progression', 'text': (
                        f"Comparação {last['previous_date']} a {last['current_date']}: "
                        + (f'{delta:+d} repetições com mesmas cargas, séries e posição registradas.'
                           if delta is not None else 'cargas, séries ou posição diferentes; trabalho não equivalente.'))})
    if 'history.load_options' in selected:
        for option in payload.get('proposals', []):
            targets = option['after'].get('nextTargets')
            if targets:
                text = ' / '.join(f"{s['load_kg']:g} kg × {s['reps']} reps" for s in targets)
                result.append({'id': 'history.load_options', 'text': (
                    f"Meta calculada para {option['before']['name']}: {text}. Não é execução realizada.")})
    if 'history.followups' in selected:
        labels = {'achieved': 'meta registrada de carga e repetições atingida',
                  'not_achieved': 'execução diferente da meta registrada de carga e repetições',
                  'inconclusive': 'comparação da meta de carga e repetições inconclusiva'}
        for followup in payload.get('followups', []):
            if followup.get('scope') != 'load_and_reps':
                continue
            result.append({'id': 'history.followups', 'text': (
                f"Proposta #{followup['proposal_id']}, {followup['exercise']} em {followup['session_date']}: "
                f"{labels[followup['status']]}. "
                + followup['limitation'])})
    return result


def proposal_justification(proposal, payload):
    """Render a source snapshot; the model supplies none of these facts or sums."""
    import copy
    from .progression import compare, convention_key, exercise_key, exposure
    from .recording_analysis import working_sets
    snapshot = payload['profile']
    profile = snapshot['profile']
    confirmed = snapshot.get('confirmed_at') and snapshot.get('version') is not None
    goal = profile.get('goal') if confirmed else None
    before, after = proposal['before'], proposal['after']
    plan = proposal.get('kind') == 'plan'
    originals = {(r['id'], e['exerciseId']): e for r in before['routines'] for e in r['exercises']} if plan else {
        (proposal['routine_id'], proposal['exercise_id']): before}
    finals = {(r['id'], e['exerciseId']): e for r in after['routines'] for e in r['exercises']} if plan else {
        (proposal['routine_id'], proposal['exercise_id']): after}
    changed = [key for key in originals.keys() | finals.keys() if originals.get(key) != finals.get(key)]
    records, calculations = [], []
    uncertainties = ['Registros de séries não confirmam técnica, dor, sono, recuperação ou descanso realmente realizado.',
                     'A proposta é uma hipótese a acompanhar, não prova de benefício individual para o objetivo.']
    if payload.get('recording_context'):
        uncertainties.append(payload['recording_context']['limitation'])
    if not goal:
        uncertainties.append('Não há objetivo confirmado disponível neste retrato do perfil.')
    current = payload['session']
    history = sorted((s for s in payload.get('recent_history', []) if s['date'] < current['date']
                      and s.get('origin') == current.get('origin')), key=lambda s: s['date'], reverse=True)
    for key in sorted(changed):
        old, new = originals.get(key), finals.get(key)
        exercise = old or new
        name = exercise['name']
        if old is None or new is None or not same_variant(old, new):
            calculations.append({'text': f"{old['name'] if old else 'Sem exercício'} → {new['name'] if new else 'Removido'}. Carga não é transferida entre movimentos."})
        convention = convention_key(exercise.get('load_convention'))
        observations = []
        for session in [current, *history]:
            if session.get('routineId') != key[0]:
                continue
            matches = [(position, e) for position, e in enumerate(session['exercises'], 1)
                       if exercise_key(e['name']) == exercise_key(name)]
            if len(matches) != 1:
                continue
            position, actual = matches[0]
            actual = {**actual, 'sets': working_sets(actual)}
            if not actual['sets']:
                continue
            if not same_variant(exercise, actual) or convention is None or convention_key(actual.get('load_convention')) != convention:
                uncertainties.append(f'{name}: registro com convenção de carga incompatível ou desconhecida não foi usado.')
                continue
            observations.append((session, actual, exposure(session, actual, position)))
            if len(observations) == 2:
                break
        for session, actual, observed in reversed(observations):
            record = {'session_id': session.get('id'), 'date': session['date'], 'routine': session['routine'],
                      'exercise': actual['name'], 'load_convention': actual['load_convention'],
                      'sets': copy.deepcopy(actual['sets'])}
            if record not in records:
                records.append(record)
            missing = sum(s['rir'] is None for s in actual['sets'])
            calculations.append({'text': f"{name}, {session['date']}: {len(actual['sets'])} séries; "
                                 f"repetições totais = {' + '.join(str(s['reps']) for s in actual['sets'])} = {observed['total_reps']}."})
            if missing:
                uncertainties.append(f"{name}, {session['date']}: RIR desconhecido em {missing} série(s), sem substituir por zero.")
        if len(observations) == 2:
            latest, previous = observations[0][2], observations[1][2]
            comparison = compare(previous, latest)
            delta = comparison['reps_delta_at_same_recorded_work']
            if delta is not None:
                calculations.append({'text': f"{name}: {latest['total_reps']} − {previous['total_reps']} = {delta:+d} repetições, com mesmas cargas, séries e posição registradas."})
            else:
                uncertainties.append(f'{name}: cargas, séries ou posição diferentes impedem comparar o trabalho como equivalente.')
        elif old and new:
            uncertainties.append(f'{name}: não há duas exposições anteriores e atuais compatíveis neste recorte.')
        if not observations:
            uncertainties.append(f'{name}: não há registro compatível para demonstrar efeito desta mudança.')
        if old and new:
            labels = {'sets': 'séries planejadas', 'minReps': 'repetições mínimas', 'maxReps': 'repetições máximas',
                      'targetRirMin': 'RIR mínimo', 'targetRirMax': 'RIR máximo', 'restSeconds': 'descanso planejado (s)'}
            for field, label in labels.items():
                a, b = old.get(field), new.get(field)
                if a != b and a is not None and b is not None:
                    calculations.append({'text': f'{name}: {label}, {a:g} → {b:g}; diferença = {b - a:+g}. É prescrição, não execução.'})
            targets = new.get('nextTargets')
            if targets and targets != old.get('nextTargets'):
                actual_sets = observations[0][1]['sets'] if observations and observations[0][0]['date'] == current['date'] else []
                for index, target in enumerate(targets):
                    text = f"{name}, meta da série {index + 1}: {target['load_kg']:g} kg × {target['reps']} reps."
                    if (index < len(actual_sets) and len(actual_sets) == len(targets)
                            and exercise_key(old['name']) == exercise_key(new['name'])
                            and convention_key(old.get('load_convention')) == convention_key(new.get('load_convention'))):
                        work = actual_sets[index]
                        text += f" Carga: {work['load_kg']:g} → {target['load_kg']:g} kg ({target['load_kg'] - work['load_kg']:+g}); reps: {work['reps']} → {target['reps']} ({target['reps'] - work['reps']:+d})."
                    calculations.append({'text': text + ' Meta não é resultado realizado.'})
            if observations and old.get('targetRirMin') is not None and old.get('targetRirMax') is not None:
                sets = observations[0][1]['sets']
                in_range = sum(old['minReps'] <= s['reps'] <= old['maxReps'] for s in sets)
                effort = sum(s['rir'] is not None and old['targetRirMin'] <= s['rir'] <= old['targetRirMax'] for s in sets)
                calculations.append({'text': f"{name}: {in_range}/{len(sets)} séries na faixa de {old['minReps']}–{old['maxReps']} reps; "
                                     f"{effort}/{len(sets)} no RIR {old['targetRirMin']:g}–{old['targetRirMax']:g}."})
    if plan:
        for side, label in [(before, 'Antes'), (after, 'Proposto')]:
            total = sum(e['sets'] for r in side['routines'] for e in r['exercises'])
            calculations.append({'text': f"{label}: {total} séries planejadas ao percorrer cada ficha uma vez. Não é volume semanal realizado."})
        if before['schedule'] != after['schedule']:
            a, b = len({e['day'] for e in before['schedule']}), len({e['day'] for e in after['schedule']})
            calculations.append({'text': f'Agenda planejada: {a} → {b} dias de musculação; diferença = {b - a:+d}.'})
    if confirmed:
        for field, label in [('excluded_exercises', 'Exercícios explicitamente excluídos'),
                             ('accepted_exercises', 'Alternativas explicitamente aceitas'),
                             ('available_days', 'Dias disponíveis por semana')]:
            value = profile.get(field)
            if value is not None and value != []:
                text = ', '.join(value) if isinstance(value, list) else str(value)
                calculations.append({'text': f'{label} no perfil confirmado: {text}.'})
    return {'goal': {'text': goal, 'profile_version': snapshot.get('version') if confirmed else None,
                     'relation': ('Este é o objetivo confirmado considerado na revisão. Os registros abaixo permitem acompanhar a proposta; não demonstram que ela produzirá esse objetivo.'
                                  if goal else 'Sem objetivo confirmado, não é possível relacionar esta proposta a uma meta pessoal.')},
            'records': records, 'calculations': calculations, 'uncertainties': list(dict.fromkeys(uncertainties)),
            'approval_required': True}
