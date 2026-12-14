"""Referência de carga derivada, sem transformar histórico em prescrição aprovada."""
from .equipment import same_variant
from .recording_analysis import working_sets, special_technique
from .progression import convention_key, normalized


def reference_convention(value):
    if normalized(value or '') == normalized('Por halter; por braço, sem valores D/E separados'):
        return 'per_dumbbell'
    return convention_key(value)


def reference_variant(exercise):
    if exercise.get('equipment') in (None, 'unknown') and reference_convention(exercise.get('load_convention')) == 'displayed_machine':
        return {**exercise, 'equipment': 'machine'}
    return exercise


def load_reference(routine, planned, ordered_sessions):
    """Read history ordered newest first by date, creation time and identifier."""
    if planned.get('nextTargets') or special_technique(planned):
        return None
    convention = reference_convention(planned.get('load_convention'))
    variant = reference_variant(planned)
    if convention is None or sum(same_variant(reference_variant(e), variant) for e in routine['exercises']) != 1:
        return None
    for session in ordered_sessions:
        if session.get('origin') != 'real':
            continue
        matching = [e for e in session['exercises'] if same_variant(reference_variant(e), variant)]
        if len(matching) != 1:
            continue
        actual = matching[0]
        if special_technique(actual):
            continue
        actual = {**actual, 'sets': working_sets(actual)}
        if reference_convention(actual.get('load_convention')) != convention or not actual['sets']:
            continue
        return {'date': session['date'], 'loads': [s['load_kg'] for s in actual['sets']]}
    return None
