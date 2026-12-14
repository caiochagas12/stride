"""Fundamentos verificáveis de ajustes numéricos, sem inferir recuperação.

As condições são uma política conservadora do produto, não dose individual ideal.
O modelo não fornece nem modifica os registros usados nesta verificação.
"""
import copy
from .equipment import same_variant, movement_key, equipment_of
from .recording_analysis import working_sets, special_technique
from .progression import compare, convention_key, exercise_key, exposure


FIELDS = {'sets', 'minReps', 'maxReps', 'targetRirMin', 'targetRirMax', 'restSeconds'}


def exercise_observations(payload, routine, planned):
    """Usa o alvo exato da ficha e a última exposição anterior, sem pular quedas."""
    current = payload['session']
    if special_technique(planned):
        return None
    key = exercise_key(planned['name'])
    convention = convention_key(planned['load_convention'])
    if sum(same_variant(e, planned) for e in routine['exercises']) != 1:
        return None

    def matching(session, require_current_routine=False):
        if (require_current_routine and session.get('routineId') != routine['id']
                or session.get('origin') != current.get('origin')):
            return None
        matches = [(i, e) for i, e in enumerate(session['exercises'], 1)
                   if same_variant(e, planned)]
        if len(matches) != 1:
            return None
        position, actual = matches[0]
        if special_technique(actual):
            return None
        actual = {**actual, 'sets': working_sets(actual)}
        return exposure(session, actual, position)

    actual = matching(current, require_current_routine=True)
    if (actual is None or convention is None or not actual['sets']
            or convention_key(actual['load_convention']) != convention
            or actual['set_count'] != planned['sets']):
        return None

    earlier = sorted((s for s in payload['recent_history'] if s['date'] < current['date']
                      and s.get('origin') == current.get('origin')), key=lambda s: s['date'], reverse=True)
    previous = None
    for session in earlier:

        if any(same_variant(e, planned) for e in session['exercises']):
            previous = matching(session)
            break
    comparable = bool(previous and convention_key(previous['load_convention']) == convention
                      and compare(previous, actual)['same_loads_sets_and_order'])
    return {'current': actual, 'previous': previous, 'comparable': comparable}


def numeric_support(payload):
    """Catálogo de condições satisfeitas por alvo; evidências são cópias dos registros."""
    result = []
    from .planning import candidates
    current = payload['session']
    filtered = {**payload, 'recent_history': [s for s in payload['recent_history']
                if s.get('origin') == current.get('origin')
                and s.get('routineId') == current.get('routineId') and s['date'] < current['date']]}
    options = candidates(filtered)
    for routine in payload['routines']:
        for planned in routine['exercises']:
            observations = exercise_observations(payload, routine, planned)
            if observations is None:
                continue
            current = observations['current']
            previous = observations['previous']
            low, high = planned.get('targetRirMin'), planned.get('targetRirMax')
            known = all(s['rir'] is not None for s in current['sets'])
            pair = [previous, current] if observations['comparable'] else []
            def all_sets(predicate):
                return bool(pair) and all(predicate(s) for item in pair for s in item['sets'])
            at_top = all_sets(lambda s: s['reps'] >= planned['maxReps'] and s['rir'] is not None
                             and low is not None and high is not None and low <= s['rir'] <= high)
            repeated_below = bool(pair) and all(
                any(s['reps'] < planned['minReps'] for s in item['sets'])
                and all(s['rir'] is not None and low is not None and s['rir'] < low for s in item['sets'])
                for item in pair)
            conditions = []
            if known and low is not None and any(s['rir'] <= low for s in current['sets']):
                conditions.append('rir_at_or_below_minimum')
            if known and high is not None and all(s['rir'] > high for s in current['sets']):
                conditions.append('rir_above_maximum')
            if at_top:
                conditions.append('two_comparable_exposures_at_top')
            if repeated_below:
                conditions.append('two_comparable_exposures_below_range')
            rest_values = []

            for option in options:
                if (option['routine_id'] == routine['id'] and option['exercise_id'] == planned['exerciseId']
                        and option['after'].get('restSeconds') != option['before'].get('restSeconds')):
                    rest_values.append(option['after']['restSeconds'])
            if rest_values:
                conditions.append('verified_rest_option')
            from .intervention_options import observed_pattern
            pattern = observed_pattern(payload, routine, planned)
            rest = planned.get('restSeconds')
            if (type(rest) is int and 30 <= rest < 180 and pair and low is not None
                    and all(len(item['sets']) >= 2
                            and len({s['load_kg'] for s in item['sets']}) == 1
                            and item['sets'][-1]['reps'] < item['sets'][0]['reps']
                            and all(s['rir'] is not None and s['rir'] < low for s in item['sets'])
                            for item in pair)):
                rest_values = sorted(set([*rest_values, min(180, rest + 30)]))
                if 'verified_rest_option' not in conditions:
                    conditions.append('verified_rest_option')
            if (pattern['status'] == 'recorded_stagnation' and type(rest) is int and 30 <= rest < 180
                    and low is not None and high is not None
                    and all(low <= s['rir'] <= high for item in pattern['observations'] for s in item['sets'])
                    and all(planned['minReps'] <= s['reps'] < planned['maxReps']
                            for item in pattern['observations'] for s in item['sets'])):
                rest_values = sorted(set([*rest_values, min(180, rest + 30)]))
                if 'verified_rest_option' not in conditions:
                    conditions.append('verified_rest_option')
            result.append({'routine_id': routine['id'], 'exercise_id': planned['exerciseId'],
                           'exercise': planned['name'], 'conditions': conditions,
                           'allowed_rest_seconds': rest_values,
                           'observed_pattern': pattern,
                           'prescription': {field: planned.get(field) for field in sorted(FIELDS)},
                           'observations': copy.deepcopy(observations)})
    return result


def validate_numeric_changes(after, payload):
    """Vincula cada campo realmente alterado a condições do próprio exercício."""
    catalogue = numeric_support(payload)
    checked = []
    originals = [(r, e) for r in payload['routines'] for e in r['exercises']]
    for final_routine, final in ((r, e) for r in after['routines'] for e in r['exercises']):
        matches = [(r, e) for r, e in originals if movement_key(e) == movement_key(final) and equipment_of(e) == equipment_of(final)
                   and convention_key(e['load_convention']) == convention_key(final['load_convention'])]
        exact = [(r, e) for r, e in matches if r['id'] == final_routine['id']
                 and e['exerciseId'] == final['exerciseId']]

        if not matches:
            continue
        pairs = exact or matches
        changed = [(r, e) for r, e in pairs if any(final.get(f) != e.get(f) for f in FIELDS)]
        if not changed:
            continue
        if len(pairs) != 1:
            raise ValueError('Prescrição numérica com alvo anterior ambíguo; preserve os valores ou a identidade da ficha.')
        routine, planned = pairs[0]
        fields = {f: final.get(f) for f in FIELDS if final.get(f) != planned.get(f)}
        if not fields:
            continue
        from .followups import awaiting_intervention
        from .intervention_options import pending_trial
        if (awaiting_intervention(payload, routine['id'], planned)
                or pending_trial(payload, routine['id'], planned['exerciseId'])):
            raise ValueError(f"{planned['name']}: intervenção aprovada ainda aguarda execuções comparáveis em duas datas. "
                             'Preserve a prescrição numérica, consulte history.interventions e esclareça lacunas; '
                             'isso não impede corrigir exclusões confirmadas.')
        support = next((s for s in catalogue if s['routine_id'] == routine['id']
                        and s['exercise_id'] == planned['exerciseId']), None)
        target = f"{routine['id']}/{planned['exerciseId']} ({planned['name']})"
        if support is None:
            raise ValueError(f'Sem observações compatíveis para {target}: confira ficha, exercício único, '
                             'convenção de carga e número de séries. Remova o ajuste numérico sem fundamento.')
        conditions = set(support['conditions'])
        field_support = {}
        for field, value in fields.items():
            old = planned.get(field)
            basis = None
            if old is not None:
                if field in ('targetRirMin', 'targetRirMax'):
                    basis = 'rir_at_or_below_minimum' if value > old else 'rir_above_maximum'
                elif field in ('sets', 'minReps', 'maxReps'):
                    basis = ('two_comparable_exposures_at_top' if value > old
                             else 'two_comparable_exposures_below_range')
                elif field == 'restSeconds' and value in support['allowed_rest_seconds']:
                    basis = 'verified_rest_option'
            if basis is None or basis not in conditions:
                raise ValueError(f'Ajuste de {field} em {target} sem fundamento verificável para '
                                 f'{old} → {value}. Condições disponíveis: {sorted(conditions)}. '
                                 'Use numeric_change_support; remova o ajuste sem suporte. '
                                 'RIR desconhecido e queda isolada não justificam essa alteração.')
            field_support[field] = {'before': old, 'after': value, 'condition': basis}
        checked.append({**support, 'destination_routine_id': final_routine['id'],
                        'destination_exercise_id': final['exerciseId'], 'fields': field_support})
    return checked
