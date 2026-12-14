"""Compact transport projections. Original records and validators remain unchanged."""
import copy
from .equipment import equipment_facts


def progression_context(progressions):
    def exposure_row(exposure):
        return [exposure['date'], exposure['routine'], exposure['position'],
                [[s['load_kg'], s['reps'], s['rir']] for s in exposure['sets']],
                exposure.get('special_technique', False)]
    result = {'set_columns': ['load_kg', 'reps', 'rir'],
              'exposure_columns': ['date', 'routine', 'position', 'sets', 'special_technique'],
              'comparison_columns': ['previous_date', 'current_date', 'same_loads_sets_and_order',
                                     'reps_delta_at_same_recorded_work', 'rir_delta_by_set'], 'items': []}
    for progression in progressions:
        groups = []
        for group in progression['groups']:
            groups.append({'convention_key': group['convention_key'], 'equipment': group.get('equipment', 'unknown'),
                'exposures': [exposure_row(e) for e in group['exposures']],
                'comparisons': [[c[key] for key in result['comparison_columns']] for c in group['comparisons']]})
        result['items'].append({'exercise': progression['exercise'], 'groups': groups,
            'unknown_convention_exposures': [exposure_row(e) for e in progression['unknown_convention_exposures']]})
    return result


def review_context(data):
    result = copy.deepcopy(data)
    result['equipment_facts'] = equipment_facts(data)
    result['facts']['history.progression'] = progression_context(data['facts']['history.progression'])
    for support in result['numeric_change_support']:
        for item in support.get('observed_pattern', {}).get('observations', []):
            for key in list(item):
                if key not in ('date', 'routine', 'position'):
                    del item[key]
        observations = support['observations']
        for key in ('current', 'previous'):
            if observations[key] is not None:
                observations[key] = {field: observations[key][field] for field in ('date', 'routine', 'position')}
    for option in result.get('eligible_alternatives', []):
        option['pattern']['observations'] = [{field: item[field] for field in ('date', 'routine', 'position')}
                                             for item in option['pattern']['observations']]
        option['monitoring'].pop('baseline', None)
    result['record_layout'] = ('As listas em history.progression usam as colunas declaradas. '
        'Todos os registros e comparações do recorte foram preservados. '
        'numeric_change_support referencia esses registros por data, ficha e posição; '
        'suas condições são calculadas e fiscalizadas pelo Python. RIR null é desconhecido, não zero.')
    return result
