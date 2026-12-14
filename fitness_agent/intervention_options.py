"""Observed patterns and bounded experiments, not diagnoses of training response."""
import copy
from .change_support import exercise_observations
from .progression import exercise_key


def observed_pattern(payload, routine, planned):
    sessions = sorted([*payload['recent_history'], payload['session']],
                      key=lambda s: s['date'], reverse=True)
    current = payload['session']
    relevant = [s for s in sessions if s['date'] <= current['date']
                and s.get('routineId') == routine['id'] and s.get('origin') == current.get('origin')
                and any(exercise_key(e['name']) == exercise_key(planned['name']) for e in s['exercises'])]
    observations = []
    for session in relevant:
        data = {**payload, 'session': session, 'recent_history': []}
        pair = exercise_observations(data, routine, planned)
        if pair is None:
            break
        item = pair['current']
        if observations and (item['date'] == observations[-1]['date']
                or item['position'] != observations[0]['position']
                or [s['load_kg'] for s in item['sets']] != [s['load_kg'] for s in observations[0]['sets']]):
            break
        observations.append(item)
        if len(observations) == 3:
            break
    observations.reverse()
    status = 'insufficient_comparable_records'
    if len(observations) == 3:
        totals = [item['total_reps'] for item in observations]
        efforts = [[s['rir'] for s in item['sets']] for item in observations]
        if any(rir is None for effort in efforts for rir in effort):
            status = 'effort_unknown'
        elif efforts[0] != efforts[1] or efforts[1] != efforts[2]:
            status = 'effort_changed'
        elif totals[0] == totals[1] == totals[2]:
            status = 'recorded_stagnation'
        elif totals[0] < totals[1] < totals[2]:
            status = 'progressing'
        elif totals[0] > totals[1] > totals[2]:
            status = 'declining'
        else:
            status = 'mixed'
    return {'status': status, 'observations': observations,
            'limitation': 'Three comparable dates are an operational signal, not proof of a plateau or its cause.'}


def monitoring_plan(pattern, field, before, after):
    result = {'version': 1, 'changed_field': field, 'before': before, 'after': after,
            'baseline': copy.deepcopy(pattern['observations'][-1:]),
            'minimum_comparable_dates': 2,
            'observe': ['actual changed prescription', 'load convention', 'loads', 'sets', 'reps', 'RIR', 'exercise order'],
            'maintain': 'Two comparable post-approval dates with more total reps and no lower RIR support keeping the trial.',
            'undo': 'Repeated lower reps or lower RIR at comparable work support proposing a reversal, subject to approval.',
            'revise': 'Unchanged results after two comparable dates support reviewing the hypothesis, not automatic escalation.',
            'inconclusive': 'Unknown execution, missing RIR, different loads, sets, order or convention prevent attributing the result.',
            'approval_required': True,
            'limitation': 'Observed association does not establish causality or an optimal dose.'}
    if field == 'sets':
        result.update(
            observe=['recorded work-set count', 'reps per remaining set', 'RIR per remaining set',
                     'same loads, convention and exercise order'],
            maintain='After two comparable dates using the approved set count, remaining sets meeting the prescribed reps and RIR support keeping the trial.',
            undo='Repeated worsening of reps per remaining set or RIR supports reviewing a reversal proposal, subject to approval.',
            revise='Unchanged or mixed results after two comparable dates support reviewing the hypothesis. Lower total reps after removing a set is not by itself deterioration.')
    return result


def eligible_options(payload):
    from .change_support import numeric_support
    from .followups import awaiting_intervention
    support = numeric_support(payload)
    result = []
    for routine in payload['routines']:
        for exercise in routine['exercises']:
            if (awaiting_intervention(payload, routine['id'], exercise)
                    or pending_trial(payload, routine['id'], exercise['exerciseId'])):
                continue
            item = next((s for s in support if s['routine_id'] == routine['id']
                         and s['exercise_id'] == exercise['exerciseId']), None)
            if item is None:
                continue
            pattern = observed_pattern(payload, routine, exercise)
            patches = []
            if 'two_comparable_exposures_below_range' in item['conditions'] and exercise['sets'] > 1:
                patches.append(('sets', exercise['sets'] - 1, 'trial_lower_recorded_volume'))
            for seconds in item['allowed_rest_seconds']:
                patches.append(('restSeconds', seconds, 'trial_more_planned_rest'))
            for field, value, hypothesis in patches:
                domain = 'volume' if field == 'sets' else 'set_rest'
                result.append({'id': f"{routine['id']}/{exercise['exerciseId']}/{field}/{value}",
                    'change': {'action': 'edit_exercise', 'routine_id': routine['id'],
                               'exercise_id': exercise['exerciseId'], 'values': {field: value}},
                    'domain': domain, 'hypothesis': hypothesis, 'pattern': pattern,
                    'evidence_ids': ['profile.goal', 'history.progression',
                                     'plan.volume' if field == 'sets' else 'session.effort'],
                    'monitoring': monitoring_plan(pattern, field, exercise[field], value)})
    return result


def trial_followups(sessions, decisions, end_date):
    from .followups import approval_time
    from .weekly import BRASILIA
    seen, result = set(), []
    for decision in sorted(decisions, key=lambda d: d['id'], reverse=True):
        proposal = decision['payload']
        if proposal.get('kind') != 'plan':
            continue
        for monitor in proposal.get('monitoring', []):
            key = (monitor.get('routine_id'), monitor.get('exercise_id'))
            if not all(key) or key in seen:
                continue
            approved = approval_time(decision.get('decided_at'))
            day = approved.astimezone(BRASILIA).date().isoformat() if approved else None
            if day is not None and day > end_date:
                continue
            seen.add(key)
            if decision['status'] != 'approved':
                continue
            routine = next((r for r in proposal['after']['routines'] if r['id'] == key[0]), None)
            exercise = next((e for e in routine['exercises'] if e['exerciseId'] == key[1]), None) if routine else None
            if exercise is None:
                continue
            eligible = [s for s in sessions if s.get('origin') == 'real' and day is not None
                        and day < s['date'] <= end_date and s.get('routineId') == key[0]]
            dates = set()
            for session in eligible:
                pair = exercise_observations({'session': session, 'recent_history': []}, routine, exercise)
                baseline = monitor.get('baseline', [])
                if pair and baseline and pair['current']['position'] == baseline[0]['position']:
                    expected = baseline[0]['sets']
                    actual = pair['current']['sets']
                    if (len({s['load_kg'] for s in expected}) == 1
                            and all(s['load_kg'] == expected[0]['load_kg'] and s['rir'] is not None for s in actual)):
                        dates.add(session['date'])
            result.append({'proposal_id': decision['id'], 'routine_id': key[0], 'exercise_id': key[1],
                           'monitoring': monitor, 'comparable_dates': sorted(dates),
                           'status': 'ready_for_record_review' if len(dates) >= 2 else 'awaiting_comparable_dates',
                           'limitation': 'Planned rest is not proof of performed rest. Review readiness is not efficacy.'})
    return result


def pending_trial(payload, routine_id, exercise_id):
    return any(item['routine_id'] == routine_id and item['exercise_id'] == exercise_id
               and item['status'] != 'ready_for_record_review' for item in payload.get('plan_trials', []))


def bind_selection(response, payload):
    selected = response.pop('selected_alternatives', [])
    if not isinstance(selected, list) or len(selected) > 1 or any(not isinstance(s, str) for s in selected):
        raise ValueError('Select at most one eligible alternative, or [] to refuse.')
    options = {item['id']: item for item in eligible_options(payload)}
    selection_source = 'model_option_id'
    if not selected and response.get('decision') == 'propose' and response.get('schedule') is None:
        match = next((option for option in options.values() if response.get('changes') == [option['change']]), None)
        if match:
            selected = [match['id']]
            response['changes'] = []
            selection_source = 'model_exact_catalogue_change'
    if not selected:
        return []
    if selected[0] not in options:
        raise ValueError('Unknown or no longer eligible alternative.')
    if response.get('decision') != 'propose' or response.get('changes') or response.get('schedule') is not None:
        raise ValueError('A selected alternative requires propose, changes=[] and schedule=null. Python binds the change.')
    option = {**options[selected[0]], 'selection_source': selection_source}
    response['changes'] = [copy.deepcopy(option['change'])]
    for key in option['evidence_ids']:
        if key not in response['evidence_ids']:
            response['evidence_ids'].append(key)
    return [option]


def proposal_monitoring(proposal, payload):
    result = []
    for item in proposal['evidence']['validated_numeric_changes']:
        routine = next(r for r in payload['routines'] if r['id'] == item['routine_id'])
        exercise = next(e for e in routine['exercises'] if e['exerciseId'] == item['exercise_id'])
        pattern = observed_pattern(payload, routine, exercise)
        for field, change in item['fields'].items():
            result.append({'routine_id': routine['id'], 'exercise_id': exercise['exerciseId'],
                           **monitoring_plan(pattern, field, change['before'], change['after'])})
    if not result:
        result.append({'observe': ['execution of the approved plan', 'comparable performance', 'confirmed objective and constraints'],
            'maintain': 'Preserve the approved plan while it satisfies confirmed constraints and comparable records do not contradict it.',
            'undo': 'Propose reversal if the approved change introduces a confirmed constraint conflict.',
            'revise': 'Review after two recorded exposures per changed exercise; missing or incomparable records remain inconclusive.',
            'approval_required': True, 'limitation': 'No causal efficacy can be inferred from these records alone.'})
    return result
