"""Cria a biblioteca local de evidências sobre perda de gordura sem esteroides."""
from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = ROOT / 'research' / 'fat_loss_evidence.sqlite'
DEFAULT_SUMMARY = ROOT / 'research' / 'fat_loss_evidence.md'
REVIEWED_ON = '2026-11-05'


PAPERS = (
    {
        'id': 'lopez_2022',
        'kind': 'systematic_review_meta_analysis',
        'year': 2022,
        'title': 'Resistance training effectiveness on body composition and body weight outcomes in individuals with overweight and obesity across the lifespan',
        'citation': 'Lopez P et al. Obesity Reviews. 2022;23(5):e13428. doi:10.1111/obr.13428',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/35191588/',
        'pmid': '35191588',
        'doi': '10.1111/obr.13428',
        'population': '114 ensaios, 4.184 pessoas com sobrepeso ou obesidade, com idades e sexos variados.',
        'intervention': 'Treino resistido, restrição calórica ou combinação com exercício aeróbico.',
        'finding': 'Treino resistido com restrição calórica reduziu gordura e, em média, manteve massa magra melhor do que estratégias sem treino resistido.',
        'limitations': 'Os protocolos e participantes foram heterogêneos. O resultado não determina número ideal de séries, déficit ou exercícios para uma pessoa.',
    },
    {
        'id': 'gray_2025',
        'kind': 'systematic_review_meta_analysis',
        'year': 2025,
        'title': 'Effect of resistance exercise on body composition, muscle strength and cardiometabolic health during dietary weight loss in people living with overweight or obesity',
        'citation': 'Gray SR et al. BMJ Open Sport & Exercise Medicine. 2025;11:e002363. doi:10.1136/bmjsem-2024-002363',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/40909191/',
        'pmid': '40909191',
        'doi': '10.1136/bmjsem-2024-002363',
        'population': 'Pessoas com sobrepeso ou obesidade em perda de peso por dieta, reunidas em revisão sistemática e meta-análise.',
        'intervention': 'Dieta com treino resistido comparada à dieta sem treino resistido.',
        'finding': 'Adicionar treino resistido protegeu contra perda de massa livre de gordura e aumentou a perda de gordura em comparação com dieta isolada.',
        'limitations': 'A certeza variou por desfecho. Não permite diagnosticar recuperação, técnica ou adesão de um aluno a partir do registro de séries.',
    },
    {
        'id': 'murphy_2022',
        'kind': 'systematic_review_meta_analysis',
        'year': 2022,
        'title': 'Energy deficiency impairs resistance training gains in lean mass but not strength: A meta-analysis and meta-regression',
        'citation': 'Murphy C, Koehler K. Scandinavian Journal of Medicine & Science in Sports. 2022;32:125-137. doi:10.1111/sms.14075',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/34623696/',
        'pmid': '34623696',
        'doi': '10.1111/sms.14075',
        'population': 'Ensaios com treino resistido por pelo menos três semanas, com e sem déficit energético.',
        'intervention': 'Treino resistido sob déficit energético comparado a treino sem déficit.',
        'finding': 'O déficit energético reduziu os ganhos de massa magra com treino resistido. Os ganhos de força não foram claramente menores. A meta-regressão estimou que cerca de 500 kcal/dia já impediu ganho médio de massa magra.',
        'limitations': 'A estimativa de 500 kcal/dia vem de uma associação entre estudos, não é uma prescrição individual nem confirma manutenção de massa muscular.',
    },
    {
        'id': 'longland_2016',
        'kind': 'randomized_controlled_trial',
        'year': 2016,
        'title': 'Higher compared with lower dietary protein during an energy deficit combined with intense exercise promotes greater lean mass gain and fat mass loss',
        'citation': 'Longland TM et al. American Journal of Clinical Nutrition. 2016;103(3):738-746. doi:10.3945/ajcn.115.119339',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/26817506/',
        'pmid': '26817506',
        'doi': '10.3945/ajcn.115.119339',
        'population': '40 homens jovens, divididos aleatoriamente em dois grupos de 20.',
        'intervention': 'Quatro semanas de déficit aproximado de 40%, treino resistido e intervalado seis dias por semana, com 1,2 ou 2,4 g/kg/dia de proteína.',
        'finding': 'O grupo de 2,4 g/kg/dia ganhou 1,2 kg de massa magra e perdeu 4,8 kg de gordura, contra 0,1 kg e 3,5 kg no grupo de 1,2 g/kg/dia.',
        'limitations': 'Déficit, frequência de treino e participantes eram específicos. O estudo não fixa uma meta de proteína segura ou necessária para todos.',
    },
    {
        'id': 'mettler_2010',
        'kind': 'randomized_controlled_trial',
        'year': 2010,
        'title': 'Increased protein intake reduces lean body mass loss during weight loss in athletes',
        'citation': 'Mettler S, Mitchell N, Tipton KD. Medicine & Science in Sports & Exercise. 2010;42(2):326-337. doi:10.1249/MSS.0b013e3181b2ef8e',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/19927027/',
        'pmid': '19927027',
        'doi': '10.1249/MSS.0b013e3181b2ef8e',
        'population': '20 atletas jovens, saudáveis e treinados em musculação.',
        'intervention': 'Duas semanas com 60% da energia habitual e aproximadamente 1,0 ou 2,3 g/kg/dia de proteína.',
        'finding': 'A ingestão de aproximadamente 2,3 g/kg/dia preservou mais massa magra do que aproximadamente 1,0 g/kg/dia durante a perda de peso curta.',
        'limitations': 'A amostra foi pequena, masculina e o corte foi severo e curto. Não mede resultado de longo prazo nem substitui avaliação alimentar individual.',
    },
    {
        'id': 'garthe_2011',
        'kind': 'randomized_controlled_trial',
        'year': 2011,
        'title': 'Effect of two different weight-loss rates on body composition and strength and power-related performance in elite athletes',
        'citation': 'Garthe I et al. International Journal of Sport Nutrition and Exercise Metabolism. 2011;21(2):97-104. doi:10.1123/ijsnem.21.2.97',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/21558571/',
        'pmid': '21558571',
        'doi': '10.1123/ijsnem.21.2.97',
        'population': '24 atletas de elite, divididos em perda mais lenta ou mais rápida.',
        'intervention': 'Perda semanal planejada de aproximadamente 0,7% ou 1,4% do peso corporal.',
        'finding': 'O estudo testou se uma perda mais lenta favorece melhor composição corporal e desempenho do que uma perda mais rápida em atletas.',
        'limitations': 'A amostra foi pequena e de atletas. A evidência apoia cautela com cortes rápidos, mas não permite impor uma taxa única para todos os alunos.',
    },
    {
        'id': 'headland_2023',
        'kind': 'systematic_review_meta_analysis',
        'year': 2023,
        'title': 'Effects of intermittent energy restriction compared with continuous energy restriction on body composition and cardiometabolic risk markers',
        'citation': 'Headland ML et al. American Journal of Clinical Nutrition. 2023. PMID:37827491',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/37827491/',
        'pmid': '37827491',
        'doi': '',
        'population': '28 ensaios em adultos saudáveis, com protocolos de janela alimentar, dias alternados ou 5:2.',
        'intervention': 'Restrição energética intermitente comparada à restrição contínua.',
        'finding': 'Com energia semelhante entre grupos, mudanças de peso e gordura foram parecidas entre restrição intermitente e contínua.',
        'limitations': 'Os protocolos diferiram entre estudos e parte deles não informou energia com precisão. Não prova que uma janela alimentar melhora adesão ou composição corporal de um indivíduo.',
    },
    {
        'id': 'ge_2020',
        'kind': 'systematic_review_network_meta_analysis',
        'year': 2020,
        'title': 'Comparison of dietary macronutrient patterns of 14 popular named dietary programmes for weight and cardiovascular risk factor reduction in adults',
        'citation': 'Ge L et al. BMJ. 2020;369:m696. doi:10.1136/bmj.m696',
        'url': 'https://pubmed.ncbi.nlm.nih.gov/32238384/',
        'pmid': '32238384',
        'doi': '10.1136/bmj.m696',
        'population': '121 ensaios com 21.942 adultos.',
        'intervention': 'Programas alimentares de baixo carboidrato, baixo teor de gordura e outros, comparados a dieta habitual.',
        'finding': 'Em seis meses, padrões baixo carboidrato e baixo teor de gordura tiveram redução de peso semelhante em média, 4,63 e 4,37 kg frente à dieta habitual.',
        'limitations': 'São médias de programas com adesão e duração diferentes. Não autoriza escolher macronutrientes sem considerar preferências, treino, saúde e consumo real.',
    },
)


CLAIMS = (
    {
        'id': 'resistance_training_preserves_more_lean_mass',
        'topic': 'treino_resistido',
        'statement': 'Durante perda de peso por dieta, treino resistido costuma preservar mais massa livre de gordura do que dieta sem treino resistido.',
        'use_when': 'Ao decidir se a musculação deve permanecer no plano enquanto a meta principal é perder gordura.',
        'do_not_conclude': 'Não conclua que toda massa magra foi preservada, que houve hipertrofia individual ou que a técnica e a recuperação estão adequadas.',
        'strength': 'alta',
        'sources': ('gray_2025', 'lopez_2022'),
    },
    {
        'id': 'larger_deficits_reduce_lean_mass_gain_probability',
        'topic': 'deficit_energetico',
        'statement': 'Quanto maior o déficit energético sustentado, menor tende a ser o ganho de massa magra com treino resistido.',
        'use_when': 'Ao discutir se uma meta de perda muito agressiva é coerente com preservar ou ganhar massa magra.',
        'do_not_conclude': 'Não calcule déficit, gasto total diário ou calorias prescritas somente com peso e registros de treino.',
        'strength': 'moderada',
        'sources': ('murphy_2022',),
    },
    {
        'id': 'protein_context_matters_in_energy_deficit',
        'topic': 'proteina',
        'statement': 'Em ensaios curtos com pessoas treinadas sob déficit, maior ingestão de proteína foi associada a menor perda ou maior ganho de massa magra do que ingestão menor.',
        'use_when': 'Ao explicar por que a ingestão de proteína deve ser avaliada quando a pessoa quer perder gordura e manter massa magra.',
        'do_not_conclude': 'Não transforme 2,3 ou 2,4 g/kg/dia em obrigação universal, nem trate proteína como substituta de energia suficiente, treino e adesão.',
        'strength': 'moderada',
        'sources': ('longland_2016', 'mettler_2010'),
    },
    {
        'id': 'slower_loss_deserves_consideration_for_athletes',
        'topic': 'velocidade_de_perda',
        'statement': 'Em atletas, perda de peso mais lenta merece consideração quando preservar desempenho e massa magra é prioridade.',
        'use_when': 'Ao avaliar se a evolução observada parece rápida demais para um aluno treinado e já relativamente magro.',
        'do_not_conclude': 'Não use uma taxa fixa sem dados de gordura corporal, histórico, saúde, ingestão, desempenho e preferência da pessoa.',
        'strength': 'baixa_a_moderada',
        'sources': ('garthe_2011', 'murphy_2022'),
    },
    {
        'id': 'fasting_is_a_format_not_a_superior_mechanism',
        'topic': 'formato_alimentar',
        'statement': 'Jejum intermitente e restrição contínua apresentaram mudanças semelhantes de peso e gordura quando a energia entre grupos foi parecida.',
        'use_when': 'Ao conversar sobre preferência por janela alimentar, dias alternados ou 5:2.',
        'do_not_conclude': 'Não descreva jejum como superior para todos, nem afirme que será sustentável para uma pessoa sem dados de adesão.',
        'strength': 'moderada',
        'sources': ('headland_2023',),
    },
    {
        'id': 'macro_pattern_has_no_universal_winner',
        'topic': 'macronutrientes',
        'statement': 'Nenhum nome de dieta define sozinho o resultado. Padrões baixo carboidrato e baixo teor de gordura tiveram perda média semelhante em seis meses nesta síntese.',
        'use_when': 'Ao evitar trocar a dieta apenas por moda ou por prometer uma queima de gordura exclusiva.',
        'do_not_conclude': 'Não ignore preferências, qualidade alimentar, saúde, desempenho no treino e acompanhamento nutricional ao escolher macronutrientes.',
        'strength': 'moderada',
        'sources': ('ge_2020',),
    },
)


def create_schema(db: sqlite3.Connection) -> None:
    db.executescript('''
        PRAGMA foreign_keys = ON;
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS papers (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            year INTEGER NOT NULL CHECK(year BETWEEN 1900 AND 2100),
            title TEXT NOT NULL,
            citation TEXT NOT NULL,
            url TEXT NOT NULL UNIQUE,
            pmid TEXT NOT NULL UNIQUE,
            doi TEXT NOT NULL,
            population TEXT NOT NULL,
            intervention TEXT NOT NULL,
            finding TEXT NOT NULL,
            limitations TEXT NOT NULL,
            excludes_anabolic_steroid_interventions INTEGER NOT NULL CHECK(excludes_anabolic_steroid_interventions IN (0, 1))
        );
        CREATE TABLE IF NOT EXISTS claims (
            id TEXT PRIMARY KEY,
            topic TEXT NOT NULL,
            statement TEXT NOT NULL,
            use_when TEXT NOT NULL,
            do_not_conclude TEXT NOT NULL,
            strength TEXT NOT NULL CHECK(strength IN ('alta', 'moderada', 'baixa_a_moderada'))
        );
        CREATE TABLE IF NOT EXISTS claim_sources (
            claim_id TEXT NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
            paper_id TEXT NOT NULL REFERENCES papers(id) ON DELETE RESTRICT,
            PRIMARY KEY (claim_id, paper_id)
        );
    ''')


def rebuild(database: Path) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as db:
        create_schema(db)
        db.execute('DELETE FROM claim_sources')
        db.execute('DELETE FROM claims')
        db.execute('DELETE FROM papers')
        db.execute('DELETE FROM metadata')
        db.executemany(
            '''INSERT INTO papers VALUES (
                :id, :kind, :year, :title, :citation, :url, :pmid, :doi,
                :population, :intervention, :finding, :limitations, 1
            )''',
            PAPERS,
        )
        for claim in CLAIMS:
            db.execute(
                '''INSERT INTO claims VALUES (:id, :topic, :statement, :use_when, :do_not_conclude, :strength)''',
                claim,
            )
            db.executemany(
                'INSERT INTO claim_sources VALUES (?, ?)',
                [(claim['id'], paper_id) for paper_id in claim['sources']],
            )
        metadata = {
            'library_name': 'Evidências sobre perda de gordura e preservação de massa magra',
            'reviewed_on': REVIEWED_ON,
            'scope': 'Adultos. Estudos com intervenção por esteroides anabolizantes foram excluídos.',
            'status': 'Biblioteca de pesquisa. Não conectada às decisões automáticas do JHONY.',
            'selection_rule': 'Somente ensaios clínicos e revisões sistemáticas ou meta-análises com população, comparação e limites registrados.',
        }
        db.executemany('INSERT INTO metadata VALUES (?, ?)', metadata.items())
        db.commit()


def read_summary(database: Path) -> dict[str, object]:
    with closing(sqlite3.connect(database)) as db:
        db.row_factory = sqlite3.Row
        metadata = dict(db.execute('SELECT key, value FROM metadata ORDER BY key'))
        papers = [dict(row) for row in db.execute('SELECT * FROM papers ORDER BY year DESC, id')]
        claims = []
        for claim in db.execute('SELECT * FROM claims ORDER BY id'):
            item = dict(claim)
            item['sources'] = [dict(row) for row in db.execute(
                '''SELECT papers.id, papers.title, papers.url FROM papers
                   JOIN claim_sources ON claim_sources.paper_id = papers.id
                   WHERE claim_sources.claim_id = ? ORDER BY papers.year DESC, papers.id''',
                (claim['id'],),
            )]
            claims.append(item)
    return {'metadata': metadata, 'papers': papers, 'claims': claims}


def write_markdown(summary: dict[str, object], output: Path) -> None:
    metadata = summary['metadata']
    lines = [
        '# Evidências sobre perda de gordura e preservação de massa magra',
        '',
        f"Revisado em {metadata['reviewed_on']}. {metadata['scope']}",
        '',
        f"Status: {metadata['status']}",
        '',
        '## Afirmações que a pesquisa sustenta',
        '',
    ]
    for claim in summary['claims']:
        sources = ', '.join(f"[{source['id']}]({source['url']})" for source in claim['sources'])
        lines.extend([
            f"### {claim['statement']}",
            '',
            f"Força da evidência nesta biblioteca: {claim['strength']}.",
            '',
            f"Usar quando: {claim['use_when']}",
            '',
            f"Não concluir: {claim['do_not_conclude']}",
            '',
            f"Fontes: {sources}.",
            '',
        ])
    lines.extend(['## Fontes', ''])
    for paper in summary['papers']:
        lines.extend([
            f"### {paper['id']}",
            '',
            f"{paper['citation']} [PubMed]({paper['url']})",
            '',
            f"População: {paper['population']}",
            '',
            f"Intervenção: {paper['intervention']}",
            '',
            f"Resultado: {paper['finding']}",
            '',
            f"Limites: {paper['limitations']}",
            '',
        ])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text('\n'.join(lines), encoding='utf8')


def check(database: Path) -> None:
    summary = read_summary(database)
    if len(summary['papers']) != len(PAPERS) or len(summary['claims']) != len(CLAIMS):
        raise SystemExit('A biblioteca não contém todas as fontes e afirmações esperadas.')
    for claim in summary['claims']:
        if not claim['sources']:
            raise SystemExit(f"A afirmação {claim['id']} não tem fonte.")
    if any(paper['excludes_anabolic_steroid_interventions'] != 1 for paper in summary['papers']):
        raise SystemExit('A biblioteca contém uma fonte fora do recorte sem esteroides.')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', type=Path, default=DEFAULT_DATABASE)
    parser.add_argument('--summary', type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    if args.check:
        check(args.database)
        print(f'Biblioteca conferida: {args.database}')
        return
    rebuild(args.database)
    summary = read_summary(args.database)
    write_markdown(summary, args.summary)
    print(json.dumps({'database': str(args.database), 'summary': str(args.summary),
                      'papers': len(summary['papers']), 'claims': len(summary['claims'])}, ensure_ascii=False))


if __name__ == '__main__':
    main()
