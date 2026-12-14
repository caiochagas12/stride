"""Biblioteca científica pequena, revisada e usada apenas em decisões previstas."""
import copy
import hashlib
import json
import re
import unicodedata


LIBRARY_VERSION = '2026-11-25.1'



REFERENCES = {
    'equipment2023': {
        'title': 'Effect of free-weight vs. machine-based strength training on maximal strength, hypertrophy and jump performance',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/37535335/',
        'domains': ('exercise_selection',),
        'product_decisions': ('Trocar a modalidade de um exercício sem transferir carga.',),
        'population': 'Adultos saudáveis dos estudos reunidos, com nível de treino e protocolos heterogêneos.',
        'outcomes': 'Força máxima, hipertrofia e desempenho de salto; ganhos de força tendem a ser específicos à modalidade testada.',
        'limitations': 'Não compara toda variação de exercício, não converte cargas e não define qual modalidade é melhor para uma pessoa.',
        'reviewed_on': '2026-11-04',
    },
    'cable2025': {
        'title': 'Dumbbell versus cable lateral raises for lateral deltoid hypertrophy: an experimental study',
        'url': 'https://pmc.ncbi.nlm.nih.gov/articles/PMC12277279/',
        'domains': ('exercise_selection',),
        'product_decisions': ('Escolher cabo ou halter para elevação lateral, sem prometer superioridade geral.',),
        'population': '24 adultos treinados, homens e mulheres de 21 a 41 anos, com pelo menos três anos de treino.',
        'outcomes': 'Espessura do deltoide lateral após oito semanas de elevação lateral com cabo ou halter.',
        'limitations': 'Estudo curto, com exercício isolado e pessoas treinadas; não se aplica automaticamente a remadas, presses ou máquinas.',
        'reviewed_on': '2026-11-04',
    },
    'acsm2026': {
        'title': 'Resistance Training Prescription for Muscle Function, Hypertrophy, and Physical Performance in Healthy Adults: An Overview of Reviews',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/41843416/',
        'domains': ('volume', 'load_reps', 'rir'),
        'product_decisions': ('Ajustar volume, faixa de repetições ou RIR dentro dos limites já calculados pelo Python.',),
        'population': 'Adultos saudáveis com 18 anos ou mais nos ensaios reunidos pelas revisões sistemáticas.',
        'outcomes': 'Força, hipertrofia, potência, resistência e desempenho físico após treino resistido de seis a 52 semanas.',
        'limitations': 'É uma síntese de médias de estudos; não prova a dose ideal individual nem confirma técnica, recuperação ou adesão.',
        'reviewed_on': '2026-11-04',
    },
    'rest2018': {
        'title': 'Effects of Rest Interval Duration in Resistance Training on Measures of Muscular Strength: A Systematic Review',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/28933024/',
        'domains': ('set_rest',),
        'product_decisions': ('Propor um teste de descanso maior quando os registros comparáveis justificarem.',),
        'population': '491 participantes de 23 estudos, homens e mulheres com níveis de treino variados.',
        'outcomes': 'Mudança de força após programas de treino com diferentes intervalos entre séries.',
        'limitations': 'Há poucos estudos de adaptação de longo prazo; não prova que um acréscimo específico de segundos funcionará para este aluno.',
        'reviewed_on': '2026-11-04',
    },
    'progression2002': {
        'title': 'Progression Models in Resistance Training for Healthy Adults',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/11828249/',
        'domains': ('load_reps',),
        'product_decisions': ('Oferecer uma meta de carga ou repetição somente após comparações calculadas pelo Python.',),
        'population': 'Adultos saudáveis; posicionamento geral do ACSM, não um estudo individual de um aluno.',
        'outcomes': 'Princípios de progressão em força e hipertrofia conforme nível de experiência e variáveis de treino.',
        'limitations': 'Fonte histórica e geral; não substitui comparações de séries, RIR, modalidade e convenção de carga registradas no Stride.',
        'reviewed_on': '2026-11-04',
    },
    'failure2023': {
        'title': 'Influence of Resistance Training Proximity-to-Failure on Skeletal Muscle Hypertrophy: A Systematic Review with Meta-analysis',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/36334240/',
        'domains': ('rir',),
        'product_decisions': ('Avaliar uma proposta de treinar até a falha sem assumir superioridade para hipertrofia.',),
        'population': 'Adultos saudáveis, com idades e experiências de treino variadas, em 15 estudos de hipertrofia.',
        'outcomes': 'Hipertrofia comparando falha e não falha, diferentes definições de falha e limiares de perda de velocidade.',
        'limitations': 'As definições de falha variaram entre estudos; não determina o RIR ideal individual nem mede a técnica do aluno.',
        'reviewed_on': '2026-11-25',
    },
    'rir2024': {
        'title': 'Exploring the Dose-Response Relationship Between Estimated Resistance Training Proximity to Failure, Strength Gain, and Muscle Hypertrophy',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/38970765/',
        'domains': ('rir',),
        'product_decisions': ('Interpretar RIR como proximidade da falha sem transformar uma estimativa em medida exata.',),
        'population': 'Participantes dos estudos de treino resistido reunidos em meta-regressões exploratórias.',
        'outcomes': 'Relação entre RIR estimado, força e hipertrofia, com ajuste para carga, volume, duração e experiência.',
        'limitations': 'O RIR dos estudos foi estimado e os modelos tiveram ajuste modesto; não define um ponto ótimo exato.',
        'reviewed_on': '2026-11-25',
    },
    'dose2025': {
        'title': 'The Resistance Training Dose Response: Meta-Regressions Exploring the Effects of Weekly Volume and Frequency on Muscle Hypertrophy and Strength Gains',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/41343037/',
        'domains': ('volume', 'split'),
        'product_decisions': ('Avaliar volume semanal e distribuição de frequência considerando retornos decrescentes.',),
        'population': '2.058 participantes de 67 estudos, em maioria homens jovens, com diferentes níveis de treino.',
        'outcomes': 'Relações de dose-resposta entre séries, frequência, hipertrofia e força.',
        'limitations': 'Meta-regressão de médias de estudos; não fornece um número universal de séries para uma pessoa.',
        'reviewed_on': '2026-11-25',
    },
    'frequency2019': {
        'title': 'How many times per week should a muscle be trained to maximize muscle hypertrophy?',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/30558493/',
        'domains': ('volume', 'split'),
        'product_decisions': ('Distribuir o volume semanal entre sessões sem afirmar vantagem automática da frequência.',),
        'population': 'Participantes dos estudos longitudinais de treino resistido incluídos na revisão sistemática.',
        'outcomes': 'Hipertrofia em diferentes frequências semanais quando o volume é ou não equiparado.',
        'limitations': 'A quantidade e qualidade dos estudos limitam a individualização; frequência não substitui adesão e recuperação.',
        'reviewed_on': '2026-11-25',
    },
    'resthypertrophy2024': {
        'title': 'Give it a rest: a systematic review with Bayesian meta-analysis on inter-set rest interval duration and muscle hypertrophy',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/39205815/',
        'domains': ('set_rest',),
        'product_decisions': ('Avaliar se um descanso curto pode limitar volume e hipertrofia sem prescrever segundos exatos.',),
        'population': 'Participantes de estudos longitudinais que compararam intervalos entre séries no treino resistido.',
        'outcomes': 'Hipertrofia com diferentes durações de descanso entre séries.',
        'limitations': 'Sugere benefício pequeno acima de 60 segundos e pouca diferença detectável acima de 90; não mede o descanso ideal individual.',
        'reviewed_on': '2026-11-25',
    },
    'prescription2023': {
        'title': 'Resistance training prescription for muscle strength and hypertrophy in healthy adults: a systematic review and Bayesian network meta-analysis',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/37414459/',
        'domains': ('volume', 'load_reps', 'split'),
        'product_decisions': ('Comparar combinações gerais de carga, séries e frequência sem copiar um ranking para o aluno.',),
        'population': 'Adultos saudáveis de 178 estudos de força e 119 estudos de hipertrofia.',
        'outcomes': 'Força e hipertrofia entre combinações de carga, número de séries e frequência semanal.',
        'limitations': 'Rankings de protocolos não provam a melhor combinação individual e não incorporam o histórico específico do Stride.',
        'reviewed_on': '2026-11-25',
    },
    'loads2021': {
        'title': 'Influence of resistance training load on skeletal muscle hypertrophy, maximal strength and neuromuscular task performance',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/33874848/',
        'domains': ('load_reps',),
        'product_decisions': ('Escolher faixa de carga e repetições distinguindo objetivo de força e hipertrofia.',),
        'population': 'Participantes de 45 estudos que compararam treino com cargas maiores e menores.',
        'outcomes': 'Hipertrofia, força máxima, força isométrica e tarefas neuromusculares.',
        'limitations': 'Não converte carga entre equipamentos nem determina quando um aluno deve progredir.',
        'reviewed_on': '2026-11-25',
    },
    'rom2021': {
        'title': 'Effects of range of motion on resistance training adaptations: A systematic review and meta-analysis',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/34170576/',
        'domains': ('exercise_selection',),
        'product_decisions': ('Avaliar amplitude de movimento como parte da execução sem diagnosticar dor ou lesão.',),
        'population': 'Participantes de 16 estudos que compararam treino com amplitude completa e parcial.',
        'outcomes': 'Força, hipertrofia, desempenho funcional e arquitetura muscular.',
        'limitations': 'A evidência foi mais clara para força e hipertrofia de membros inferiores; não prova que amplitude completa seja adequada com dor.',
        'reviewed_on': '2026-11-25',
    },
    'order2020': {
        'title': 'What influence does resistance exercise order have on muscular strength gains and muscle hypertrophy?',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/32077380/',
        'domains': ('exercise_selection', 'split'),
        'product_decisions': ('Avaliar a posição de um exercício no treino conforme a prioridade, sem presumir condições equivalentes.',),
        'population': 'Participantes dos estudos longitudinais que compararam ordens de exercícios no treino resistido.',
        'outcomes': 'Força e hipertrofia sob diferentes ordens de exercícios.',
        'limitations': 'Poucos estudos de hipertrofia e protocolos heterogêneos; não permite comparar cargas entre posições diferentes.',
        'reviewed_on': '2026-11-25',
    },
    'weightlossrt2025': {
        'title': 'Effect of resistance exercise on body composition, muscle strength and cardiometabolic health during dietary weight loss',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/40909191/',
        'domains': ('body_goal',),
        'product_decisions': ('Relacionar manutenção do treino resistido à preservação de massa livre de gordura durante perda de peso.',),
        'population': 'Pessoas com sobrepeso ou obesidade em estudos de perda de peso com dieta, com ou sem treino resistido.',
        'outcomes': 'Massa livre de gordura, massa de gordura, força e indicadores cardiometabólicos.',
        'limitations': 'Resultados de grupos não confirmam preservação muscular individual e não substituem medidas corporais comparáveis.',
        'reviewed_on': '2026-11-25',
    },
    'calorieexercise2026': {
        'title': 'Effects of Calorie Restriction With and Without Strength, Endurance or Mixed Training on Fat-Free and Skeletal Muscle Mass',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/42144246/',
        'domains': ('body_goal',),
        'product_decisions': ('Limitar conclusões sobre preservação de massa muscular durante restrição calórica.',),
        'population': '1.455 participantes com sobrepeso ou obesidade de 34 ensaios randomizados.',
        'outcomes': 'Massa livre de gordura e massa muscular com restrição calórica isolada ou combinada a exercício.',
        'limitations': 'Somente dois estudos relataram massa muscular esquelética; não define a prescrição individual de treino ou dieta.',
        'reviewed_on': '2026-11-25',
    },
}

DOMAIN_TERMS = {
    'exercise_selection': ('exercicio', 'equipamento', 'maquina', 'cabo', 'halter', 'modalidade', 'substituir'),
    'volume': ('volume', 'frequencia', 'dose'),
    'split': ('divisao', 'split', 'frequencia', 'distribuicao', 'ordem'),
    'load_reps': ('carga', 'repeticao', 'repeticoes', 'rep', 'reps', 'progressao', 'forca'),
    'rir': ('rir', 'falha', 'reserva', 'esforco'),
    'set_rest': ('descanso', 'intervalo', 'rest'),
    'body_goal': ('emagrecimento', 'gordura', 'massa', 'peso', 'deficit', 'defice'),
}

RETRIEVAL_VERSION = '2026-11-30.1'

_UNCOVERED_TOPICS = {
    'nutrition': {'proteina', 'proteinas', 'protein', 'proteins'},
    'diagnosis': {'diagnostico', 'diagnosticar', 'diagnosis', 'diagnose'},
    'anabolic_steroids': {'testosterona', 'testosterone', 'anabolizante', 'anabolizantes', 'steroids'},
}

_STOP_WORDS = {
    'a', 'ao', 'as', 'com', 'da', 'das', 'de', 'do', 'dos', 'e', 'em', 'na', 'nas',
    'no', 'nos', 'o', 'os', 'para', 'por', 'que', 'um', 'uma',
}


def _fingerprint(references):
    encoded = json.dumps(references, ensure_ascii=False, sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()


def validate_library():
    """Evita uma nova fonte sem decisão, limites ou data de revisão declarados."""
    required = {'title', 'url', 'domains', 'product_decisions', 'population', 'outcomes', 'limitations', 'reviewed_on'}
    for reference_id, reference in REFERENCES.items():
        if not isinstance(reference_id, str) or not reference_id:
            raise ValueError('A biblioteca científica contém um identificador inválido.')
        if set(reference) != required:
            raise ValueError(f'A fonte {reference_id} não tem os campos obrigatórios.')
        if (not reference['url'].startswith('https://') or not all(isinstance(value, str) and value.strip()
                for field in required - {'domains', 'product_decisions'} for value in [reference[field]])):
            raise ValueError(f'A fonte {reference_id} tem dados incompletos.')
        if not reference['domains'] or not reference['product_decisions']:
            raise ValueError(f'A fonte {reference_id} não declara o uso permitido.')


def reference_snapshot(reference_ids):
    """Cópia imutável de leitura que fica dentro da proposta salva."""
    validate_library()
    selected = {reference_id: copy.deepcopy(REFERENCES[reference_id]) for reference_id in reference_ids}
    return {'version': LIBRARY_VERSION, 'fingerprint': _fingerprint(selected), 'references': selected}


def reference_snapshot_for_urls(urls):
    by_url = {reference['url']: reference_id for reference_id, reference in REFERENCES.items()}
    return reference_snapshot([by_url[url] for url in urls])


def _terms(text):
    normalized = unicodedata.normalize('NFKD', text.casefold())
    plain = ''.join(character for character in normalized if not unicodedata.combining(character))
    return {term for term in re.findall(r'[a-z0-9]+', plain) if len(term) > 1 and term not in _STOP_WORDS}


def search_references(query='', decision_domains=None, limit=3):
    """Return a small, auditable evidence packet for one coaching decision."""
    validate_library()
    if not isinstance(query, str):
        raise ValueError('A consulta científica deve ser um texto.')
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 5:
        raise ValueError('O limite da busca científica deve ficar entre 1 e 5.')

    available_domains = {domain for reference in REFERENCES.values() for domain in reference['domains']}
    requested_domains = tuple(dict.fromkeys(decision_domains or ()))
    if any(not isinstance(domain, str) or domain not in available_domains for domain in requested_domains):
        raise ValueError('A busca científica recebeu um domínio desconhecido.')

    query_terms = _terms(query)
    inferred_domains = {
        domain for domain, aliases in DOMAIN_TERMS.items()
        if query_terms.intersection(aliases)
    }
    if (query_terms.intersection({'esperar', 'aguardar', 'pausa', 'wait', 'pause'})
            and query_terms.intersection({'serie', 'series', 'set', 'sets'})):
        inferred_domains.add('set_rest')
    uncovered_topics = sorted(
        topic for topic, terms in _UNCOVERED_TOPICS.items() if query_terms.intersection(terms)
    )
    target_domains = set(requested_domains) or inferred_domains
    if not query_terms and not target_domains:
        raise ValueError('Informe uma dúvida ou um domínio para a busca científica.')

    ranked = []
    candidates = () if uncovered_topics else REFERENCES.items()
    for reference_id, reference in candidates:
        reference_domains = set(reference['domains'])
        if target_domains and not target_domains.intersection(reference_domains):
            continue
        title_terms = _terms(reference['title'])
        decision_terms = _terms(' '.join(reference['product_decisions']))
        outcome_terms = _terms(reference['outcomes'])
        context_terms = _terms(' '.join((reference['population'], reference['limitations'])))
        score = 10 * len(target_domains.intersection(reference_domains))
        score += 4 * len(query_terms.intersection(title_terms))
        score += 3 * len(query_terms.intersection(decision_terms))
        score += 2 * len(query_terms.intersection(outcome_terms))
        score += len(query_terms.intersection(context_terms))
        if not target_domains and score == 0:
            continue
        ranked.append((score, reference_id, reference))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    matches = []
    for score, reference_id, reference in ranked[:limit]:
        matches.append({
            'reference_id': reference_id,
            'matched_domains': sorted(target_domains.intersection(reference['domains']) or reference['domains']),
            'title': reference['title'],
            'url': reference['url'],
            'product_decisions': list(reference['product_decisions']),
            'population': reference['population'],
            'outcomes': reference['outcomes'],
            'limitations': reference['limitations'],
            'reviewed_on': reference['reviewed_on'],
        })
    return {
        'query': query.strip(),
        'requested_domains': list(requested_domains),
        'inferred_domains': sorted(inferred_domains),
        'library_version': LIBRARY_VERSION,
        'retrieval_version': RETRIEVAL_VERSION,
        'uncovered_topics': uncovered_topics,
        'available_references': len(REFERENCES),
        'returned_references': len(matches),
        'limit': limit,
        'matches': matches,
    }
