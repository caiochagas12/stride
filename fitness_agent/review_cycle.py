"""Completion rules for a single explicitly bounded training cycle."""


def completed_cycle(routine_ids, repetitions, events):
    """Return the completed prefix, including explicitly declared lost records.

    The caller supplies events for this cycle only, in execution order.
    Each event identifies a routine and has status 'recorded' or 'record_lost'.
    """
    sequence = tuple(routine_ids)
    if not sequence or type(repetitions) is not int or repetitions < 1:
        raise ValueError('Informe a sequência do ciclo e um número positivo de repetições.')

    completed = []
    for event in events:
        expected = sequence[len(completed) % len(sequence)]
        if event['routine_id'] != expected or event['status'] not in ('recorded', 'record_lost'):
            return None
        completed.append(event)
        if len(completed) == len(sequence) * repetitions:
            return tuple(completed)
    return None
