"""Contradições factuais conhecidas na revisão, sem compreensão universal de texto."""
import re
from .progression import normalized


def validate_claims(response, payload):
    """Verifica hipótese E lacunas, pois uma lacuna também pode inventar um fato."""
    from .coach_review import history_coverage
    coverage = history_coverage(payload)
    current_sets = [s for e in payload['session']['exercises'] for s in e['sets']]
    history_sets = [s for h in payload['recent_history'] for e in h['exercises'] for s in e['sets']]
    all_sets = current_sets + history_sets
    current_known = bool(current_sets) and all(s['rir'] is not None for s in current_sets)
    all_known = bool(all_sets) and all(s['rir'] is not None for s in all_sets)
    routine = next((r for r in payload['routines'] if r['id'] == payload['session'].get('routineId')), None)
    below_range = False
    outside_rir = False
    if routine:
        from .progression import exercise_key
        planned = {exercise_key(e['name']): e for e in routine['exercises']}
        below_range = any(s['reps'] < planned[exercise_key(e['name'])]['minReps']
                          for e in payload['session']['exercises'] if exercise_key(e['name']) in planned
                          for s in e['sets'])
        outside_rir = any(s['rir'] is not None and (
            s['rir'] < planned[exercise_key(e['name'])].get('targetRirMin', 1)
            or s['rir'] > planned[exercise_key(e['name'])].get('targetRirMax', 2))
            for e in payload['session']['exercises'] if exercise_key(e['name']) in planned for s in e['sets'])
    texts = [response['hypothesis'], *response['uncertainties']]
    for raw in texts:
        text = normalized(raw)
        for clause in re.split(r'[;!?]|\.(?!\d)', text):
            if not clause.strip():
                continue
            if re.search(r'tecnica (?:foi |foram )?mantida', clause):
                raise ValueError('Técnica não foi medida. Não afirme que foi mantida.')
            absent_rir = re.search(r'rir (?:ausente|nao (?:foi |foram )?(?:registrad|informad))', clause)
            generic_rir_rule = re.fullmatch(r'\s*rir ausente (?:e|permanece) desconhecido(?:,? nao zero)?\s*', clause)
            if absent_rir and not generic_rir_rule and 'nao ha rir ausente' not in clause:
                refers_history = bool(re.search(r'anterior|historico|registros|recentes', clause))
                if all_known or (current_known and not refers_history):
                    raise ValueError('RIR está registrado no escopo citado, inclusive RIR 0 quando presente. '
                                     'Não trate zero como ausente nem invente ausência nas lacunas.')
            observed_rir = re.search(r'\brir (\d+(?:[.,]\d+)?) em todas as series', clause)
            future_rir = re.search(r'(?:meta|alvo|prescrev|planejad).*rir', clause)
            if observed_rir and not future_rir:
                claimed = float(observed_rir[1].replace(',', '.'))
                if not current_known or any(s['rir'] != claimed for s in current_sets):
                    raise ValueError('O RIR declarado para todas as séries não corresponde aos registros; '
                                     'RIR desconhecido deve continuar desconhecido.')
            if (not current_known and re.search(r'sem variacao de rir|rir mantido', clause)
                    and not future_rir):
                raise ValueError('Há RIR desconhecido nesta sessão. Não afirme RIR mantido ou sem variação na execução.')
            if any(s['rir'] == 0 for s in current_sets) and re.search(
                    r'sem (?:sinais|evidencia|evidencias) de (?:plato ou )?falha muscular', clause):
                raise ValueError('Há séries com RIR 0 registrado. Não descreva ausência de sinais de falha muscular; '
                                 'cite o RIR registrado sem inferir recuperação ou causa.')
            if below_range and re.search(r'(?:repeticoes|carga e repeticoes).*dentro da faixa', clause):
                if not re.search(r'nao .*dentro da faixa', clause):
                    raise ValueError('Há repetições abaixo do mínimo prescrito. Não afirme que estão dentro da faixa.')
            if outside_rir and re.search(r'com rir dentro do alvo|rir (?:esta |estao )?dentro do alvo', clause):
                raise ValueError('Há RIR fora do alvo prescrito. Não descreva todos os RIR como dentro do alvo.')
            if below_range and re.search(r'(?:reducao|queda).*tendencia natural de progressao', clause):
                raise ValueError('Queda de repetições não comprova progressão natural. Descreva a queda sem atribuir causa.')
            if re.search(r'reavali|proxim|futur|meta|talvez|pode|podem', clause):
                continue
            for number in re.findall(r'\b(?:em|por|durante) (\d+) semanas\b', clause):
                if int(number) * 7 > coverage['elapsed_days'] + 6:
                    raise ValueError(f"Histórico disponível tem {coverage['elapsed_days']} dias decorridos; não invente duração maior.")
            for number in re.findall(r'\b(\d+) semanas completas\b', clause):
                if int(number) * 7 > coverage['elapsed_days']:
                    raise ValueError(f"Não há {number} semanas completas: cobertura de {coverage['elapsed_days']} dias decorridos.")
            for number in re.findall(r'\b(?:foram|total de) (\d+) series\b', clause):
                if int(number) != payload['working_sets']:
                    raise ValueError(f"A sessão tem {payload['working_sets']} séries registradas. Use os totais do Python.")
            if not history_sets and re.search(r'(?:em relacao a|comparad[ao] com a) sessao anterior', clause):
                raise ValueError('Não há sessão anterior disponível para essa comparação.')
