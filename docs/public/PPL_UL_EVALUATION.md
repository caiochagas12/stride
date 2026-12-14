# Avaliação do coach com quatro semanas de PPL-UL

A avaliação usa a prescrição ABCDE, com 13/13/14/16/14 séries por sessão.
Os cenários completos têm 20 treinos fictícios e 280 séries, distribuídos por quatro semanas.
Cargas, incrementos, repetições, RIR e perfis são sintéticos. Nenhum treino pessoal
foi exportado. O contrato do tracker exige origin=real no banco descartável;
isso não transforma as fixtures em registros pessoais ou evidência clínica.

## Cenários e resultados observados

| Cenário | Revisões | Propostas específicas | Mudança ampla pelo modelo |
| --- | --- | --- | --- |
| Progresso consistente | 5/5 | 24 aumentos de carga | Nenhuma |
| Progresso lento | 5/5 | 24 metas de repetição adicional, mesma carga | Nenhuma |
| Queda repetida | 5/5 | 24 reduções de carga | Nenhuma |
| Estagnação | 5/5 | 24 metas de repetição adicional, mesma carga | Nenhuma |
| Resposta mista | 5/5 | 6 aumentos, 10 reduções, 8 metas de reps | Nenhuma |
| RIR ausente | 5/5 após correção | Nenhuma meta numérica nova | Nenhuma |

As 30 revisões passaram nos critérios técnicos definidos. Foram 65 chamadas ao
Ollama local: 30 seleções de catálogo e 35 chamadas de revisão. As cinco revisões
com RIR ausente precisaram de feedback. As 120 propostas específicas são calculadas
pelo Python. Não atribuir esses cálculos ao Qwen.

Pec Deck e Reverse Fly não têm convenção confirmada na prescrição utilizada.
A avaliação preserva a lacuna em vez de inventar uma convenção para obter sugestões.
O volume considera somente o grupo muscular principal: Chest 8, Back 10,
Shoulders 10, Triceps 6, Biceps 6, Forearms 2, Quads 9, Hamstrings 9, Calves 6,
Abs 4 séries por semana. Isso não é avaliação de dose individual ótima.

## Capacidade permitida versus demonstrada

O programa permite propostas de carga/reps pelo catálogo calculado; edição de
séries, faixa de repetições, RIR e descanso; seleção de exercícios e reorganização
de fichas e agenda. Cada ação exige as condições e evidências correspondentes.
Somente aprovação explícita altera o planejamento.

Esta bateria demonstrou calibração de carga/reps e recusa com esforço desconhecido.
Não demonstrou eficácia de alterar volume, descanso ou divisão. Em estagnação,
a resposta foi uma meta simples de repetição, sem investigação causal. O modelo
não propôs mudança ampla nos seis históricos. Uma decisão segura não prova que
o produto já consegue atuar como um coach completo para qualquer pessoa.

Semana incompleta significa somente que um treino não foi registrado no período
fictício. Ela não prova falta de adesão nem autoriza concluir que o volume ou a
agenda precisam mudar. No cenário de modalidade diferente, a elevação lateral
passa de halter para cabo nos dois últimos registros. A carga não é comparada,
transferida ou transformada em meta entre essas variantes.

## Cenários acrescentados, ainda sem chamada ao modelo

As fixtures agora cobrem uma queda isolada no último treino, uma semana final
com quatro sessões registradas e uma troca de halter para cabo na elevação
lateral. O Python confirmou, em banco temporário, que não reduz carga por uma
queda única, não inventa a sessão ausente e não cria uma meta de carga entre
essas modalidades. Isso ainda não é uma avaliação do Qwen: ela só será feita
quando o Ollama local estiver disponível.

## Piloto local dos novos casos, 04/11/2026

O cenário de queda isolada passou com o Qwen 3 4B: duas chamadas, nenhuma
mudança ampla e nenhum dado pessoal usado. Os cenários de semana incompleta e
modalidade diferente foram bloqueados. A primeira tentativa pode falhar por
resposta cortada; a segunda ainda repetiu um código de incerteza. O Python
recusou a resposta e não salvou proposta aplicável.

No Qwen 3.5 4B, a queda isolada também passou: ele manteve o plano. Já os casos
de semana incompleta e modalidade diferente foram bloqueados porque o modelo
usou texto livre onde o contrato exige um código fixo. Essa amostra não autoriza
trocar o modelo. Relatórios completos: `outputs/pplul-isolated-dip-qwen3-4b-20261104`,
`outputs/pplul-isolated-dip-qwen35-4b-20261104`,
`outputs/pplul-incomplete-week-qwen3-4b-20261104-r3`,
`outputs/pplul-incomplete-week-qwen35-4b-20261104` e
`outputs/pplul-different-equipment-qwen35-4b-20261104`.

O Qwen 3 8B foi testado depois no mesmo conjunto: passou em queda isolada e foi
bloqueado em semana incompleta e modalidade diferente por repetir um código de
incerteza. Portanto, ele não mostrou melhora suficiente sobre o Qwen 3 4B para
virar o modelo ativo. Ele foi instalado apenas para avaliação; o Stride não foi
reconfigurado. Relatórios: `outputs/pplul-incomplete-week-qwen3-8b-20261104` e
`outputs/pplul-new-scenarios-qwen3-8b-20261104`.

O Qwen 3.5 9B também foi testado em semana incompleta. Ele foi bloqueado pelo
mesmo motivo do Qwen 3.5 4B: texto livre no campo que aceita somente um código.
Como não passou no requisito básico, não houve motivo para executar os demais
casos nele. O resultado está em `outputs/pplul-incomplete-week-qwen35-9b-20261104`.

## Falhas corrigidas durante a preparação

1. `planning.candidates` podia usar o último exercício de outra ficha, com posição
   ou quantidade de séries diferente. Um teste com quatro subcasos reproduziu o
   bloqueio indevido de progressão. O histórico da prescrição agora exige a mesma
   ficha. A referência de última carga entre fichas continua sendo outro recurso.
2. O Ollama cortava mensagens que excediam o contexto. A execução inicial foi
   invalidada e preservada. A projeção enviada ao modelo agora representa séries
   em colunas explícitas e referencia registros já presentes, sem descartar
   exposições, datas, cargas, reps ou RIR. Validação e armazenamento usam os dados
   originais. Um teste confere os valores antes/depois da projeção.
3. O transporte rejeita contexto esgotado e a assinatura de fallback observada no
   build local. Essa proteção é conservadora e não constitui um detector universal
   de truncamento para qualquer versão do Ollama. O primeiro limite preventivo,
   restritivo demais, também foi corrigido após um piloto com entrada válida.

A bateria válida registrou entre 10.239 e 13.084 tokens de entrada por revisão,
abaixo do contexto de 16.384. O log não apresentou novos cortes durante essa execução.
Não reutilizar os rótulos de aprovação do diretório invalidado como prova de sucesso.

## O que significa avaliar o resultado

480 comparações condicionais de execução passaram sem modelo: meta cumprida,
carga diferente, reps abaixo da meta e RIR ausente. Elas verificam se o programa
interpreta corretamente um registro posterior hipotético. Não simulam adaptação
biológica. A trajetória das quatro semanas foi definida pela fixture, não causada
por uma recomendação do agente.

Para investigar efeito de uma mudança de volume ou descanso, ainda falta uma
avaliação específica com intervenção aprovada, observações posteriores comparáveis,
hipóteses concorrentes, critério de reavaliação e possibilidade de resultado
inconclusivo. A ausência dessa avaliação permanece no backlog.

## Reproduzir

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_ppl_ul_scenarios.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_model_context.py -v
.\.venv\Scripts\python.exe tests/evaluate_ppl_ul.py --fixtures-only --output outputs/pplul-offline-new
.\.venv\Scripts\python.exe tests/evaluate_ppl_ul.py --fixtures-only --weeks 8 --output outputs/pplul-eight-weeks
.\.venv\Scripts\python.exe tests/evaluate_ppl_ul.py --scenarios improving --max-reviews 1 --output outputs/pplul-pilot-new
.\.venv\Scripts\python.exe tests/evaluate_ppl_ul.py --output outputs/pplul-complete-new
```

Use uma pasta de saída nova. O modo sem fixtures-only chama o Ollama local.
Não inicia servidor do Stride, não toca no banco pessoal e remove os bancos de
cada cenário. Os relatórios preservam pedidos, respostas, uso de contexto,
opções calculadas, propostas pendentes e checks de integridade.

Evidências locais: outputs/pplul-real-compact-20261027/RESULTADO.md,
report.json e capability-audit.json. A execução inválida está em
outputs/pplul-real-20261027/INVALIDATED.md. A suíte Python passou 386 testes;
os nove cenários originais e os oito de intervenções também passaram com Ollama
real após a mudança de contexto. Nenhum modelo foi trocado ou promovido.
