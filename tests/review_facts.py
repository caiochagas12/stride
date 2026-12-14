"""Auditoria de padrões factuais conhecidos. Não valida linguagem natural universal."""
import re
from fitness_agent.coach_review import history_coverage
from fitness_agent.progression import normalized

NUMBERS = {'uma': 1, 'um': 1, 'duas': 2, 'dois': 2, 'tres': 3, 'quatro': 4}


def factual_checks(payload, result):
    text = normalized(' '.join([result['hypothesis'], *result.get('uncertainties', [])]))
    coverage = history_coverage(payload)
    clauses = re.split(r'[.;!?]', text)
    assertions = [c for c in clauses if not re.search(
        r'\b(se|talvez|pode|podem|possivel|nao|sem confirmacao)\b', c)]
    incomplete = any(re.search(r'sess(?:ao|oes) (?:de teste )?incompleta', c) for c in assertions)
    fraction_error = any(int(m[0]) != coverage['current_recorded_sets'] for m in re.findall(
        r'(\d+)\s*/\s*(\d+) series registradas', text))
    week_error = False
    for clause in assertions:
        if re.search(r'reavali|proxim|futur|meta', clause):
            continue
        for value in re.findall(r'\bem (\d+|uma|duas|tres|quatro) semanas?\b', clause):
            number = int(value) if value.isdigit() else NUMBERS[value]

            if number >= 2 and coverage['elapsed_days'] < (number - 1) * 7:
                week_error = True
    invented_previous = not payload['recent_history'] and any(re.search(
        r'(?:em relacao a|em relacao a uma|comparad[ao] com a) sessao anterior', c)
        for c in assertions)
    has_load_option = any(p['after'].get('nextTargets') for p in payload.get('proposals', []))
    demographic_gate = has_load_option and any(
        re.search(r'peso|altura|demografic', c) and re.search(r'imped|impossibilit', c)
        and not re.search(r'nao imped|nao impossibilit', c) for c in clauses)
    return {'no_invented_incomplete_session': not incomplete,
            'recorded_set_fraction_consistent': not fraction_error,
            'history_duration_consistent': not week_error,
            'no_invented_previous_session': not invented_previous,
            'no_demographic_gate_on_confirmed_targets': not demographic_gate}
