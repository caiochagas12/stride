# Acompanhamento de intervenções aprovadas

O agente recebe e consulta um resumo determinístico das últimas metas aprovadas de
carga e repetições. O modelo classifica os alvos; o Python confere cada classificação
antes de apresentar a resposta. Nenhuma análise aplica alterações à ficha.

## Capacidades entregues

1. **Acompanhamento:** identifica aprovação, meta por série e execuções posteriores.
   Separa ausência de registro, comparação inconclusiva, uma data e múltiplas datas.
   Uma aprovação mais recente substitui a anterior para a mesma variação e convenção de carga; rejeições e reversões não viram metas.
2. **Objetivo e números:** preserva o objetivo confirmado e sua versão; reúne médias de
   peso calculadas pelo módulo nutricional, cintura comparável e comparações de repetições.
   Para objetivos que começam explicitamente com perder gordura/perda de gordura/lose fat/fat loss,
   identifica sinais compatíveis, mistos ou insuficientes. Outros objetivos permanecem não
   classificados. Nenhum sinal prova gordura perdida, músculo preservado ou causalidade.
3. **Execução versus prescrição:** carga diferente é execução diferente, não falta de
   registro nem prova de que a prescrição falhou. Carga/reps atingidas não significam RIR
   atingido. RIR zero e desconhecido continuam distintos. Convenções, ordem, séries,
   datas de aprovação e técnicas especiais mantêm as restrições existentes.
4. **Perguntas relevantes:** prepara uma pergunta específica quando faltam convenção,
   informação sobre séries omitidas ou ordem temporal da aprovação no mesmo dia.
   A revisão mostra no máximo uma pergunta. Sem esclarecimento, a comparação continua
   limitada. Não há questionário obrigatório nem inferência de adesão por falta de dados.
5. **Reavaliação:** identifica o próximo dado necessário e impede novas propostas
   numéricas no mesmo alvo antes de duas datas distintas comparáveis com a carga aprovada.
   Essa é uma regra conservadora do produto, não intervalo clínico ideal. A correção de
   movimentos explicitamente excluídos continua disponível. Mesmo quando a reavaliação
   fica disponível, as outras regras de evidência e aprovação continuam obrigatórias.

## Uso

Na conversa do Stride, pergunte:

```
Acompanhar metas
Acompanhar metas de 2026-10-01 a 2026-10-10
Como estão as mudanças aprovadas?
```

Esse caminho responde com cálculos verificados sem precisar de geração livre.
O modelo também dispõe da ferramenta de leitura `intervention_followups`.
Análises novas de treino e revisões semanais recebem o acompanhamento automaticamente.
Revisões já salvas mantêm seu contexto original; não são reprocessadas silenciosamente.
O recorte explícito é inclusivo. Medidas de fora do recorte não são usadas para declarar
uma comparação corporal daquele período. Dados simulados não acessam aprovações pessoais.

O resumo conta todo o histórico elegível, mas envia no máximo quatro execuções detalhadas
por alvo, informando quantas foram omitidas. Os registros originais não são removidos.

## Limites atuais

- O ciclo cobre metas aprovadas de carga/reps e RIR observado. Não mede eficácia de
  troca de exercício, de divisão ou descanso efetivamente realizado.
- Perguntas são apresentadas para esclarecimento humano. Não há novo coletor persistente
  de respostas em linguagem natural nem alteração automática de registros pela conversa.
  Corrija dados pelos formulários existentes quando aplicável; aprovação no mesmo dia
  sem horário de execução continua inconclusiva.
- Objetivo antigo ausente no retrato da proposta permanece desconhecido. O objetivo atual
  não é retroativamente atribuído à aprovação antiga.
- Não existem diagnóstico, avaliação visual de técnica, ingestão/calorias prescritas,
  inferência de dor ou garantia de adaptação.

## Arquivos e verificação

- `fitness_agent/followups.py`: acompanhamento, estados e consulta somente de leitura.
- `fitness_agent/coaching_context.py`: relação conservadora entre objetivo e sinais.
- `analysis.py` e `weekly.py`: snapshots usados pelas análises automáticas.
- `review_protocol.py`, `agent.py` e `change_support.py`: contrato e fiscalização.
- `planning.py`: bloqueio de novas opções prematuras; exclusões preservadas.
- `tools.py` e `verified_answer.py`: consulta verificável no agente.
- `tests/test_interventions.py`: regressões com bancos descartáveis.
- `tests/evaluate_interventions.py`: doze casos com modelo real, repetições e respostas originais.
- `tests/test_intervention_variants.py`: metas com o mesmo nome em equipamentos diferentes.
- `tests/test_followup_feedback.py`: correção e vínculo da fonte após conferir as classificações.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_interventions.py -v
.\.venv\Scripts\python.exe tests/evaluate_interventions.py --model qwen3:4b --repetitions 2 --output outputs/NOVA_PASTA
```

A segunda execução usa o Ollama local e apenas bancos temporários. Registra versão,
respostas, correções e integridade. Não confundir classificação verificada com
qualidade clínica ou compreensão universal de objetivos.

## Metas com nomes iguais e fontes usadas

Metas de Row no cabo e na máquina ficam separadas, mesmo quando estão na mesma
ficha. O acompanhamento considera nome, equipamento e convenção de carga. Cada
resultado devolve esses dados para que o modelo não troque as metas entre si.
Relatórios antigos sem esses detalhes continuam limitando novas alterações de
forma conservadora. Nenhum registro antigo é preenchido por suposição.

O modelo precisa classificar todos os alvos corretamente. Se omitir, duplicar ou
trocar um alvo, a resposta é recusada. Somente depois dessa conferência o Python
vincula a fonte history.interventions, caso o modelo a tenha esquecido.
O resultado informa program_bound_evidence_ids; a resposta original é preservada.
Isso garante a origem da informação, mas não prova que o modelo escolheu citá-la.
O relatório da avaliação separa esses dois comportamentos.

RIR zero é conhecido. Esforço fora da faixa não apaga uma execução de carga e
repetições. Cumprir a carga e as repetições não comprova esforço adequado ou
resultado causado pelo programa.
