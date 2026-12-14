"""Objective-linked observations, without diagnosing adaptation or prescribing a diet."""


def goal_evidence(profile, body, progression, *, start_date=None):
    from .progression import normalized
    in_period = start_date is None or body['previous']['start'] >= start_date
    delta = body['delta_kg'] if in_period else None
    direction = 'unknown' if delta is None else 'down' if delta < 0 else 'up' if delta > 0 else 'unchanged'
    performance = []
    for exercise in progression:
        for group in exercise['groups']:
            if group['comparisons']:
                last = group['comparisons'][-1]
                performance.append({'exercise': exercise['exercise'],
                    'previous_date': last['previous_date'], 'current_date': last['current_date'],
                    'reps_delta_at_same_recorded_work': last['reps_delta_at_same_recorded_work']})
    goal = profile['profile'].get('goal')
    loss_goal = normalized(goal or '').startswith(('perder gordura', 'perda de gordura', 'lose fat', 'fat loss'))
    deltas = [item['reps_delta_at_same_recorded_work'] for item in performance]
    relation = 'unclassified_goal'
    if loss_goal:
        relation = ('insufficient_evidence' if delta is None or not deltas or any(d is None for d in deltas)
                    else 'signals_consistent' if delta < 0 and all(d >= 0 for d in deltas)
                    else 'mixed_signals')
    return {'goal': goal, 'profile_version': profile.get('version'), 'goal_relation': relation,
            'reference_date': body['reference_date'],
            'weight': {'direction': direction, 'delta_kg': delta,
                       'recent': body['recent'] if in_period else None,
                       'previous': body['previous'] if in_period else None,
                       'within_requested_period': in_period},
            'waist_delta_cm': body['waist_delta_cm'] if (start_date is None or
                body.get('previous_waist') and body['previous_waist']['date'] >= start_date) else None,
            'performance': performance,
            'limitations': ['Medidas e desempenho são sinais separados a discutir em relação ao objetivo confirmado.',
                'Variação de peso ou cintura não quantifica gordura, músculo ou eficácia da intervenção.',
                'Não há meta numérica de peso, prazo ou ingestão inventada; sem cobertura suficiente, tendência desconhecida.']}


def goal_evidence_text(evidence):
    lines = [f"Objetivo confirmado: {evidence['goal'] or 'não informado'}. Perfil: {evidence['profile_version']}."]
    labels = {
        'unclassified_goal': 'O objetivo não tem uma regra numérica específica cadastrada; apresento os sinais sem declarar sucesso ou fracasso.',
        'insufficient_evidence': 'Ainda faltam sinais comparáveis de peso ou desempenho para relacionar os dois ao objetivo.',
        'signals_consistent': 'A média de peso caiu e as comparações disponíveis de repetições não caíram, com mesmo trabalho registrado. Sinais compatíveis com a direção do objetivo, sem comprovar perda de gordura ou preservação muscular.',
        'mixed_signals': 'Os sinais disponíveis não confirmam conjuntamente queda do peso médio e manutenção das repetições comparáveis. Isso não comprova falha do plano nem justifica uma mudança isoladamente.',
    }
    lines.append(labels[evidence.get('goal_relation', 'unclassified_goal')])
    weight = evidence['weight']
    if not weight.get('within_requested_period', True):
        lines.append('O intervalo solicitado não contém as duas janelas completas de sete dias; comparação de peso não incluída.')
    elif weight['delta_kg'] is None:
        lines.append('Peso: cobertura insuficiente para comparar as duas janelas de sete dias.')
    else:
        lines.append(f"Peso: variação entre médias de sete dias {weight['delta_kg']:+.2f} kg.")
    if evidence['waist_delta_cm'] is not None:
        lines.append(f"Cintura comparável: {evidence['waist_delta_cm']:+g} cm.")
    for item in evidence['performance']:
        delta = item['reps_delta_at_same_recorded_work']
        lines.append(f"{item['exercise']}, {item['previous_date']} a {item['current_date']}: "
                     + ('trabalho registrado diferente; não equivalente.' if delta is None else
                        f'{delta:+d} repetições com mesmas cargas, séries e posição.'))
    return '\n'.join([*lines, *evidence['limitations']])
