"""Prioridades calculadas para a próxima revisão do aluno atual."""


def review_readiness(payload, *, numeric_support, eligible_alternatives):
    """Classifica fatos de revisão sem atribuir causa ou eficácia ao treino."""
    items, seen = [], set()

    def add(kind, priority, routine_id='', exercise_id='', evidence_ids=()):
        key = (kind, routine_id, exercise_id)
        if key not in seen:
            seen.add(key)
            items.append({'kind': kind, 'priority': priority, 'routine_id': routine_id,
                          'exercise_id': exercise_id, 'evidence_ids': list(evidence_ids)})

    for proposal in payload.get('proposals', []):
        if proposal.get('after', {}).get('nextTargets'):
            add('ready_for_progression', 'review_now', proposal['routine_id'], proposal['exercise_id'],
                ('history.load_options', 'history.progression'))

    for option in eligible_alternatives:
        if option.get('hypothesis') == 'trial_lower_recorded_volume':
            add('possible_repeated_decline', 'review_now', option['change']['routine_id'],
                option['change']['exercise_id'], option['evidence_ids'])
        elif option.get('pattern', {}).get('status') == 'recorded_stagnation':
            add('alternative_eligible', 'review_now', option['change']['routine_id'],
                option['change']['exercise_id'], option['evidence_ids'])

    for trial in payload.get('plan_trials', []):
        if trial.get('status') == 'ready_for_record_review':
            add('intervention_ready_for_review', 'review_now', trial['routine_id'], trial['exercise_id'],
                ('history.plan_trials', 'history.interventions'))

    for intervention in payload.get('interventions', {}).get('interventions', []):
        if intervention.get('reassessment', {}).get('status') == 'ready_for_record_review':
            add('intervention_ready_for_review', 'review_now', intervention['routine_id'], '',
                ('history.interventions',))

    if payload.get('rir_counts', {}).get('unknown', 0):
        add('insufficient_data', 'needs_context', evidence_ids=('session.effort',))

    for support in numeric_support:
        if support.get('observed_pattern', {}).get('status') == 'effort_unknown':
            add('insufficient_data', 'needs_context', support['routine_id'], support['exercise_id'],
                ('session.effort', 'history.progression'))

    if not items:
        add('no_action_needed', 'none')
    return {'items': items,
            'limitation': 'A prioridade usa somente registros compatíveis. Não diagnostica dor, técnica, sono, recuperação ou causa de uma queda.'}
