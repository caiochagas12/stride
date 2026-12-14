# Avaliação do acompanhamento de metas

Foram usados somente dados fictícios e bancos descartáveis. Nenhum treino pessoal foi consultado nesta avaliação.

## Resultados

| Etapa | Análises aceitas | Chamadas ao modelo |
|---|---:|---:|
| Oito casos existentes | 8/8 | 11 |
| Doze casos, duas repetições, antes do ajuste da correção | 22/24 | 34 |
| Aviso mais claro, ainda dependente da citação do modelo | 22/24 | 34 |
| Classificações verificadas e fonte vinculada pelo Python | 24/24 | 32 |

Na última etapa, 16 análises passaram na primeira resposta e 8 precisaram de uma correção. A origem do acompanhamento foi citada pelo modelo em 22 respostas finais; em 2, o Python a vinculou somente depois de verificar todas as classificações.

Isso não significa que o modelo acertou todas as primeiras respostas. A inclusão da fonte pelo Python não conta como escolha do modelo de citá-la. Não foram alteradas as respostas originais guardadas nos relatórios.

## Casos repetidos

- Meta ainda sem execução registrada.
- Uma data registrada.
- Duas datas registradas.
- Carga diferente da meta.
- Convenção de carga desconhecida.
- RIR ausente.
- Aprovação e treino no mesmo dia, sem ordem confirmada.
- Meta substituída por aprovação mais recente.
- RIR zero conhecido.
- Equipamento diferente.
- Equipamento desconhecido.
- Duas metas com o mesmo nome em equipamentos diferentes, com resultados diferentes.

## Falhas corrigidas

1. O Python mantinha apenas uma das metas com nome igual. Agora separa nome, equipamento e convenção. Resultados de cabo e máquina não se substituem.
2. A primeira correção não mencionava todos os requisitos do acompanhamento. O aviso agora inclui a fonte obrigatória e a regra de RIR.
3. O modelo continuou omitindo a fonte em dois casos de RIR zero, mesmo com classificações corretas. A fonte agora é vinculada pelo Python após conferir os alvos; omissões, duplicações e classificações erradas continuam recusadas.

## Proteções e limites

- 422 testes Python passaram. Foram incluídos testes que reproduziram as falhas antes das correções.
- Os bancos e as informações enviadas ao modelo permaneceram iguais antes e depois das 24 análises finais.
- As fichas não são alteradas sem aprovação. Registros antigos não foram reescritos.
- A interface não mudou. Não foram repetidos testes de frontend para esta alteração de análise.
- Duas repetições por caso são uma amostra pequena. Isso não demonstra confiabilidade universal, eficácia do treino ou qualidade clínica.
- Os casos de incerteza continuam abertos para novos problemas concretos.

Os relatórios JSON completos estão em outputs/intervention-followup-*-2026-10-28/report.json. Para repetir, use tests/evaluate_interventions.py --repetitions 2 --output outputs/UMA_PASTA_NOVA.
