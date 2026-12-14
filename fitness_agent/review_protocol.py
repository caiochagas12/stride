"""Decisão do modelo com justificativa e lacunas ancoradas no snapshot Python.

O modelo continua propondo alterações. O protocolo retira apenas a narração
livre dos fatos e a invenção de lacunas, não os validadores das alterações.
"""
import copy
import json


def correction_feedback(error, payload):
    from .coach_review import context
    snapshot = context(payload)
    if 'códigos únicos de review_protocol.uncertainty_codes' in str(error):
        return json.dumps({
            'error': str(error),
            'required_correction': (
                'Corrija somente uncertainties: cada código pode aparecer uma vez. '
                'Remova qualquer repetição. Se não houver uma lacuna específica a informar, use []. '
                'Mantenha os demais campos do JSON válidos.'),
            'allowed_uncertainty_codes': list(uncertainty_catalogue(payload)),
        }, ensure_ascii=False)
    if any(not violation['exercise_id'] for violation in snapshot['constraint_violations']):
        return json.dumps({
            'error': str(error),
            'required_correction': (
                'Corrija o JSON e todos os conflitos confirmados, sem inventar dados. '
                'A decisão deve ser propose. A quantidade final de fichas e os dias agendados '
                'devem caber na disponibilidade confirmada. Use remove_routine se precisar '
                'reduzir fichas e ajuste schedule se necessário. Editar apenas reps, RIR ou '
                'descanso não resolve excesso de fichas. Cite as evidências usadas; preserve '
                'os limites de volume e as demais validações. Não aplique a proposta.'),
            'confirmed_constraints': {
                'available_days': payload['profile']['profile']['available_days'],
                'routine_ids': [routine['id'] for routine in payload['routines']],
                'scheduled_days': sorted({entry['day'] for entry in payload['schedule']}),
            },
            'evidence_ids': [key for key in ('profile.availability', 'plan.volume', 'history.weeks')
                             if key in snapshot['facts']],
        }, ensure_ascii=False)
    return (f'A proposta foi bloqueada pelo validador: {error}. Corrija o JSON sem inventar dados. '
            'Se não houver mudança justificável, use maintain ou insufficient_data, changes=[] e schedule=null.')


REASONS = {'maintain': 'no_broad_change', 'propose': 'supported_change',
           'insufficient_data': 'context_missing'}
REASON_TEXT = {
    'no_broad_change': 'Sem proposta de mudança ampla nesta revisão. Metas específicas calculadas permanecem separadas; manter não confirma recuperação, técnica ou eficácia.',
    'supported_change': 'Proposta de ajuste para sua aprovação, condicionada aos fatos e às regras verificadas pelo programa.',
    'context_missing': 'Contexto insuficiente para uma mudança ampla fundamentada nesta revisão.',
}


def uncertainty_catalogue(payload):
    profile = payload['profile']['profile']
    result = {
        'recovery_unmeasured': 'Sono, dor e recuperação atuais não foram medidos nesta análise.',
        'technique_unmeasured': 'A técnica de execução não foi medida.',
        'performed_rest_unknown': 'O descanso efetivamente realizado não foi registrado.',
        'session_completion_unknown': 'Não foi confirmada a conclusão integral das sessões.',
    }
    if not profile.get('goal'):
        result['goal_missing'] = 'Objetivo confirmado ausente.'
    if any(s['rir'] is None for e in payload['session']['exercises'] for s in e['sets']):
        result['rir_unknown'] = 'Há RIR não informado nesta sessão; esforço nessas séries permanece desconhecido, não zero.'
    if len({m['date'] for m in payload.get('weight_measurements', [])}) < 2:
        result['body_trend_unknown'] = 'Não há pesagens datadas suficientes para uma tendência corporal.'
    if profile.get('available_days') is None:
        result['availability_unknown'] = 'Disponibilidade semanal não confirmada.'
    return result


def protocol_context(payload):
    return {'version': 'facts-and-decisions-v1', 'reason_codes': REASONS,
            'uncertainty_codes': uncertainty_catalogue(payload),
            'instruction': ('hypothesis deve ser o código correspondente à decision; uncertainties contém '
                            'somente códigos disponíveis, sem repetir nenhum código. Não escreva frases nesses campos. '
                            'Os campos changes, assessment, evidence_ids, reference_ids e schedule '
                            'seguem o contrato. eligible_alternatives são experiências elegíveis, não recomendações obrigatórias. '
                            'Para escolher uma, envie selected_alternatives=[id], decision=propose, hypothesis=supported_change, '
                            'changes=[] e schedule=null; o Python vincula alteração, evidências e acompanhamento. '
                            'Use [] para recusar. Não combine escolha com alterações livres. Os demais campos '
                            'mantêm o contrato de revisão e todas as validações. '
                            'Se history.interventions estiver presente, consulte e cite esse acompanhamento. '
                            'O Python calcula os estados de execução e reavaliação das metas aprovadas. '
                            'Não devolva intervention_assessments no JSON. Carga/reps atingidas não confirmam RIR '
                            'nem eficácia da intervenção. Ausência de registro não comprova falta de adesão. '
                            'Nenhuma mudança será aplicada.')}


def decode_response(response, payload):
    from .coach_review import context
    if not isinstance(response, dict):
        raise ValueError('A revisão deve ser um objeto JSON.')
    has_interventions = bool(payload.get('interventions', {}).get('interventions'))
    if has_interventions and not isinstance(response.get('evidence_ids'), list):
        raise ValueError('evidence_ids deve ser uma lista de fontes.')
    decision = response.get('decision')
    if decision not in REASONS or response.get('hypothesis') != REASONS[decision]:
        raise ValueError('Use hypothesis como código correspondente à decision em review_protocol.reason_codes; não envie texto livre.')
    codes = response.get('uncertainties')
    catalogue = uncertainty_catalogue(payload)
    if (not isinstance(codes, list) or len(codes) > 8
            or any(not isinstance(c, str) or c not in catalogue for c in codes)
            or len(set(codes)) != len(codes)):
        raise ValueError('Use somente códigos únicos de review_protocol.uncertainty_codes; não invente lacunas.')
    if (payload['working_sets'] > 0
            and payload['rir_counts'].get('unknown', 0) == payload['working_sets']
            and (not isinstance(response.get('assessment'), dict)
                 or response['assessment'].get('rir') != 'insufficient_data' or 'rir_unknown' not in codes)):
        raise ValueError('RIR desconhecido em todas as séries de trabalho: use assessment.rir=insufficient_data '
                         'e uncertainties com rir_unknown. Não use maintain ou propose nesse domínio. '
                         'Avalie os demais domínios separadamente, apenas com as evidências disponíveis.')
    if not payload['profile']['profile'].get('goal') and decision != 'insufficient_data':
        raise ValueError('Objetivo confirmado ausente: use insufficient_data e context_missing, sem alterações.')
    if (payload['profile']['profile'].get('goal') and context(payload)['constraint_violations']
            and decision != 'propose'):
        raise ValueError('Há conflito objetivo confirmado. Proponha corrigi-lo; não o esconda como manutenção ou dados insuficientes.')
    decoded = copy.deepcopy(response)
    if has_interventions:
        decoded.pop('intervention_assessments', None)
        if 'history.interventions' not in decoded['evidence_ids']:
            decoded['evidence_ids'].append('history.interventions')
    decoded['hypothesis'] = REASON_TEXT[response['hypothesis']]
    decoded['uncertainties'] = [catalogue[c] for c in codes]


    violations = context(payload)['constraint_violations']
    targets = {(v['routine_id'], v['exercise_id']) for v in violations if v['exercise_id']}
    if isinstance(decoded.get('changes'), list) and isinstance(decoded.get('evidence_ids'), list):
        linked_exclusion = any(isinstance(change, dict)
            and change.get('action') in ('replace_exercise', 'remove_exercise')
            and (change.get('routine_id'), change.get('exercise_id')) in targets for change in decoded['changes'])
        if linked_exclusion and 'profile.exclusions' not in decoded['evidence_ids']:
            decoded['evidence_ids'].append('profile.exclusions')
    if decoded.get('schedule') == payload.get('schedule', []):
        decoded['schedule'] = None
    return decoded


def grounded_reason(proposal, response):
    """Descreve o que foi validado, sem atribuir causalidade ou dose ideal."""
    if proposal is None:
        return response['hypothesis']
    pieces = []
    evidence = proposal['evidence']
    conditions = {
        'rir_at_or_below_minimum': 'RIR conhecido no mínimo prescrito ou abaixo dele',
        'rir_above_maximum': 'RIR conhecido acima do máximo prescrito',
        'two_comparable_exposures_at_top': 'duas exposições comparáveis no topo da faixa com RIR no alvo',
        'two_comparable_exposures_below_range': 'duas exposições comparáveis abaixo da faixa e do alvo de RIR',
        'verified_rest_option': 'opção de descanso recalculada pela regra conservadora',
    }
    labels = {'sets': 'séries', 'minReps': 'mínimo de reps', 'maxReps': 'máximo de reps',
              'targetRirMin': 'RIR mínimo', 'targetRirMax': 'RIR máximo', 'restSeconds': 'descanso em segundos'}
    for item in evidence.get('validated_numeric_changes', []):
        for field, change in item['fields'].items():
            pieces.append(f"{item['exercise']}: propor {labels[field]} de {change['before']} para {change['after']}; "
                          f"fundamento: {conditions[change['condition']]}.")
    exclusions = evidence['facts'].get('profile.exclusions', [])
    from .progression import exercise_key
    excluded = {exercise_key(n) for n in exclusions}
    for old_routine in proposal['before']['routines']:
        for old in old_routine['exercises']:
            if exercise_key(old['name']) in excluded:
                pieces.append(f"{old['name']} consta nas exclusões confirmadas; a proposta retira esse movimento. Carga não será transferida.")
    if not pieces:
        domains = ', '.join(sorted(e['domain'] for e in evidence.get('validated_support', [])))
        pieces.append(f'Proposta de revisão nos domínios {domains}, com evidências disponíveis e limites verificados pelo programa.')
    suffix = ' Regra conservadora do produto, não prova de dose ideal. Nenhuma mudança foi aplicada; depende da sua aprovação.'

    result = ''
    for piece in pieces:
        if len(result) + len(piece) + len(suffix) + 1 > 1800:
            break
        result += (' ' if result else '') + piece
    return result + suffix
