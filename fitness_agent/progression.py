"""Identidade e comparação de registros, sem estimar recuperação ou força máxima."""
import unicodedata
from .equipment import equipment_of, movement_key
from .recording_analysis import working_sets, special_technique
from .exercise_names import ENGLISH_NAMES


def normalized(value):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFD', value.casefold())
                            if unicodedata.category(c) != 'Mn').split())


ALIASES = {normalized(k): normalized(v) for k, v in ENGLISH_NAMES.items()}


def exercise_key(name):
    key = normalized(name)
    return ALIASES.get(key, key)


CONVENTIONS = {
    'total_plates': ('Total de anilhas dos dois lados', 'Total loaded plates (both sides)',
                     'Total loaded plates (both sides, excluding bar)'),
    'plates_per_side': ('Anilhas por lado', 'Plates per side', 'Weight per side'),
    'displayed_machine': ('Indicada na máquina', 'Displayed machine load'),
    'per_dumbbell': ('Por halter', 'Weight per dumbbell', 'Per dumbbell'),
    'bar_and_plates': ('Total bar + plates', 'Total da barra e anilhas'),
}
CONVENTION_KEYS = {normalized(value): key for key, values in CONVENTIONS.items() for value in values}
UNKNOWN = {'', 'nao informada', 'not recorded', 'unknown', 'total weight'}


def convention_key(value):
    key = normalized(value or '')
    return None if key in UNKNOWN else CONVENTION_KEYS.get(key, key)


def exposure(session, exercise, position):
    sets = working_sets(exercise)
    return {'date': session.get('date', session.get('performed_on')), 'routine': session['routine'],
            'exercise': exercise['name'], 'load_convention': exercise['load_convention'], 'equipment': equipment_of(exercise),
            'equipment_unknown': equipment_of(exercise) == 'unknown',
            'position': position, 'sets': sets, 'set_count': len(sets),
            **({'special_technique': True, 'superset_group': exercise.get('superset_group')} if special_technique(exercise) else {}),
            'total_reps': sum(s['reps'] for s in sets),
            'load_reps_kg': round(sum(s['load_kg'] * s['reps'] for s in sets), 4),
            'missing_rir': sum(s['rir'] is None for s in sets)}


def comparison_limitations(previous, current):
    reasons = []
    if previous.get('equipment_unknown') or current.get('equipment_unknown'):
        reasons.append('equipment_unknown')
    if equipment_of(previous) != equipment_of(current):
        reasons.append('different_equipment')
    if previous.get('special_technique') or current.get('special_technique'):
        reasons.append('special_technique_not_comparable')
    if previous['set_count'] != current['set_count']:
        reasons.append('different_set_count')
    if previous['position'] != current['position']:
        reasons.append('different_exercise_order')
    before = [s['load_kg'] for s in previous['sets']]
    after = [s['load_kg'] for s in current['sets']]
    if before != after:
        reasons.append('different_loads')
    return reasons


def same_comparison_setup(previous, current):
    return set(comparison_limitations(previous, current)) <= {'different_loads'}


def compare(previous, current):
    reasons = comparison_limitations(previous, current)
    same_work = not reasons
    return {'previous_date': previous['date'], 'current_date': current['date'],
            'same_loads_sets_and_order': same_work, 'limitations': reasons,
            'total_reps_delta': current['total_reps'] - previous['total_reps'],
            'load_reps_kg_delta': round(current['load_reps_kg'] - previous['load_reps_kg'], 4),
            'reps_delta_at_same_recorded_work': current['total_reps'] - previous['total_reps'] if same_work else None,
            'rir_delta_by_set': [b['rir'] - a['rir'] if a['rir'] is not None and b['rir'] is not None else None
                                 for a, b in zip(previous['sets'], current['sets'])] if same_work else None}


def progress_from_sessions(sessions, name):
    groups = {}
    unknown = []
    for session in sorted(sessions, key=lambda s: s.get('date', s.get('performed_on'))):
        for position, exercise in enumerate(session['exercises'], 1):
            if movement_key(exercise) != movement_key({'name': name}):
                continue
            item = exposure(session, exercise, position)
            if not item['sets']:
                continue
            key = convention_key(exercise['load_convention'])
            if key is None:
                unknown.append(item)
            else:
                groups.setdefault((key, equipment_of(exercise)), []).append(item)
    return {'exercise': name, 'groups': [
        {'convention_key': key[0], 'equipment': key[1], 'exposures': entries,
         'comparisons': [compare(a, b) for a, b in zip(entries, entries[1:])]}
        for key, entries in groups.items()], 'unknown_convention_exposures': unknown,
        'has_data': bool(groups or unknown),
        'limitations': ['Convenções diferentes não são comparadas.',
                       'Mesma carga registrada não comprova mesma máquina, técnica, descanso ou recuperação.',
                       'Carga × repetições é um índice do registro, não medida de estímulo nem força máxima.',
                       'RIR ausente permanece desconhecido. Não diagnosticar platô automaticamente.']}


def compact_progress_history(sessions, name, recent_limit=3):
    """Keep one oldest comparable baseline and a fixed number of recent exposures."""
    if recent_limit < 1:
        raise ValueError('recent_limit precisa ser pelo menos 1.')
    progress = progress_from_sessions(sessions, name)
    groups = []
    for group in progress['groups']:
        exposures = group['exposures']
        latest = exposures[-1]
        comparable = [entry for entry in exposures if same_comparison_setup(entry, latest)]
        recent = comparable[1:][-recent_limit:]
        groups.append({
            'convention_key': group['convention_key'],
            'equipment': group['equipment'],
            'exposure_count': len(exposures),
            'comparable_count': len(comparable),
            'not_comparable_count': len(exposures) - len(comparable),
            'omitted_comparable_count': max(0, len(comparable) - 1 - len(recent)),
            'baseline': comparable[0] if comparable else None,
            'recent': recent,
        })
    unknown = progress['unknown_convention_exposures']
    compact_unknown = unknown[:1] + unknown[1:][-recent_limit:]
    return {
        'exercise': progress['exercise'],
        'has_data': progress['has_data'],
        'groups': groups,
        'unknown_convention_exposure_count': len(unknown),
        'unknown_convention_exposures': compact_unknown,
        'limitations': progress['limitations'],
    }


def exercise_progress(db_path, exercise_name, start_date, end_date, origin='real'):
    if not isinstance(exercise_name, str) or not exercise_name.strip() or len(exercise_name) > 200:
        raise ValueError('Informe o nome específico do exercício.')
    from .tools import list_sessions
    records = list_sessions(db_path, start_date, end_date, origin)
    return {'origin': origin, 'start_date': start_date, 'end_date': end_date,
            **progress_from_sessions(records['sessions'], exercise_name)}


def format_progress(result):
    """A apresentação numérica também é determinística, sem somar RIR pelo modelo."""
    lines = [f"Exercício: {result['exercise']}",
             f"Período: {result['start_date']} a {result['end_date']} · origem {result['origin']}."]
    if not result['has_data']:
        return '\n'.join(lines + ['Não há registros correspondentes nesse período.'])
    for group in result['groups']:
        entries = group['exposures']
        lines.append(f"\nConvenção: {entries[-1]['load_convention']}. {len(entries)} exposições registradas.")
        for entry in entries[-6:]:
            sets = ' / '.join(f"{s['load_kg']:g} kg × {s['reps']} · RIR {s['rir'] if s['rir'] is not None else 'não informado'}" for s in entry['sets'])
            lines.append(f"{entry['date']}: {sets}.")
        if not group['comparisons']:
            lines.append('Ainda não há duas exposições para comparar nesta convenção.')
        else:
            last = group['comparisons'][-1]
            if last['same_loads_sets_and_order']:
                lines.append(f"Últimas duas exposições: {last['total_reps_delta']:+d} repetições com as mesmas cargas, séries e posição registradas.")
            else:
                lines.append('As últimas exposições diferem em carga, séries ou posição; não são trabalho equivalente.')
    if result['unknown_convention_exposures']:
        lines.append(f"{len(result['unknown_convention_exposures'])} exposições sem convenção definida; carga não comparada.")
    lines.append('Isso não confirma platô nem recuperação. Técnica, máquina e descanso podem ser desconhecidos. RIR não é somado entre séries.')
    return '\n'.join(lines)
