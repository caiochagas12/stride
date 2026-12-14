"""Answers assembled from read-only tool results, never from model prose."""
from contextlib import closing
from .storage import connect


def query_context(db_path, origin, reference_day, *, profile=None):
    goal = {'status': 'not_applicable', 'value': None, 'profile_version': None,
            'confirmed_at': None, 'source': None}
    if origin == 'real':
        if profile is None:
            from .profile import load_profile
            profile = load_profile(db_path)
        value = profile['profile'].get('goal')
        goal = {'status': 'confirmed' if value else 'missing', 'value': value,
                'profile_version': profile['version'], 'confirmed_at': profile['confirmed_at'],
                'source': 'athlete_profile_versions'}
    with closing(connect(db_path)) as db:
        row = db.execute('SELECT MIN(performed_on),MAX(performed_on),COUNT(*) FROM sessions WHERE origin=?',
                         (origin,)).fetchone()
    return {'reference_date': reference_day.isoformat(), 'origin': origin,
            'first_recorded_date': row[0], 'last_recorded_date': row[1], 'recorded_sessions': row[2],
            'goal': goal}


def goal_response(question, context):
    from .progression import normalized
    text = normalized(question).rstrip('?.!').strip()
    if text not in {'qual meu objetivo', 'qual e meu objetivo', 'qual e o meu objetivo',
                    'qual o meu objetivo', 'what is my goal', "what's my goal"}:
        return None
    goal = context['goal']
    if goal['status'] == 'confirmed':
        answer = f"Objetivo confirmado: {goal['value']}"
        status = 'record_facts'
    elif goal['status'] == 'missing':
        answer = 'Não há objetivo confirmado no perfil. Não vou inventar um objetivo.'
        status = 'insufficient_evidence'
    else:
        answer = 'Consultas simuladas não utilizam o objetivo do perfil pessoal.'
        status = 'insufficient_evidence'
    return {'answer': answer, 'tool_calls': [], 'origin': context['origin'],
            'verification': {'status': status, 'scope': 'Read from the confirmed profile. No workout effectiveness judgment.'}}


def verified_response(calls, origin):
    valid = [call for call in calls if isinstance(call.get('result'), dict)
             and 'error' not in call['result'] and call['tool'] in
             ('period_summary', 'weekly_summary', 'list_sessions', 'exercise_progress', 'intervention_followups')]
    if not valid:
        return {'answer': 'I could not establish an answer from your records. Include an exercise name and a complete date range, or ask for this week.',
                'tool_calls': calls, 'origin': origin,
                'verification': {'status': 'insufficient_evidence', 'scope': 'No supported record query succeeded.'}}
    progress = next((call for call in reversed(valid) if call['tool'] == 'exercise_progress'), None)
    call = progress or valid[-1]
    result = call['result']
    if call['tool'] == 'intervention_followups':
        from .followups import intervention_text
        answer = intervention_text(result)
        has_data = bool(result['interventions'])
    elif progress:
        from .progression import format_progress
        answer = format_progress(result)
        has_data = result.get('has_data', False)
    elif call['tool'] in ('period_summary', 'weekly_summary'):
        has_data = result['has_data']
        answer = (f"{result['week_start']} to {result['week_end']} (inclusive).\n"
                  f"{result['session_count']} recorded workouts · {result['working_sets']} working sets.")
        for muscle, group in result['by_muscle'].items():
            answer += f"\n{muscle}: {group['sets']} sets · {group['reps']} reps · {group['missing_rir']} sets without RIR."
        if not has_data:
            answer += '\nNo workouts recorded in this period.'
    else:
        sessions = result['sessions']
        has_data = bool(sessions)
        answer = f'{len(sessions)} workouts retrieved.'
        if not sessions:
            answer += '\nNo workouts recorded in this period.'
        for session in sessions:
            answer += f"\n\n{session['performed_on']} · {session['routine']}"
            for exercise in session['exercises']:
                answer += f"\n{exercise['name']} · {exercise['load_convention']}"
                for index, entry in enumerate(exercise['sets'], 1):
                    rir = 'not recorded' if entry['rir'] is None else entry['rir']
                    answer += f"\nSet {index}: {entry['load_kg']} kg × {entry['reps']} reps · RIR {rir}"
    return {'answer': answer, 'tool_calls': calls, 'origin': origin,
            'verification': {'status': 'record_facts' if has_data else 'no_records',
                             'scope': 'Calculated from retrieved records. This is not a judgment of training effectiveness.'}}


def requested_progress_exercise(db_path, question, origin):
    import re
    from .progression import normalized, exercise_key
    from .exercise_names import ENGLISH_NAMES, english_exercise_name
    text = normalized(question)
    if not re.search(r'\b(compare|comparison|progress|progression|evolucao|progresso|comparar|comparacao)\b', text):
        return None
    with closing(connect(db_path)) as db:
        names = [row[0] for row in db.execute('SELECT DISTINCT e.name FROM exercises e JOIN sessions s ON s.id=e.session_id WHERE s.origin=?', (origin,))]
    known = {exercise_key(name): english_exercise_name(name) for name in names}
    aliases = {name: exercise_key(name) for name in names}
    aliases.update({name: exercise_key(name) for name in ENGLISH_NAMES if exercise_key(name) in known})
    matches = []
    for alias, key in aliases.items():
        for match in re.finditer(r'(?<!\w)' + re.escape(normalized(alias)) + r'(?!\w)', text):
            matches.append((match.start(), match.end(), key))
    keys = {key for start, end, key in matches if not any(a <= start and b >= end and b-a > end-start for a,b,_ in matches)}
    return known[next(iter(keys))] if len(keys) == 1 else None
