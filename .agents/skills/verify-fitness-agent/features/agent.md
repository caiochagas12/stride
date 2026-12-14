# Agente e propostas

## Sub-features

- Consulta do histórico pelo Ollama.
- Propostas com aprovação, recusa e desfazer.
- Resumo semanal e decisões futuras.
- Ausência de propostas não deve gerar avisos de manutenção repetitivos.

## How to get to it (user POV)

Navegação > Agent. A conversa contém Question, Ask agent e Consulted records.
Propostas exibem Approve, Reject e Undo change conforme o estado.
Conferir os rótulos no AX atual de AgentChat.tsx antes de clicar.

## Driving it with CUA e control.py

O worker está desligado na instância padrão. Verificar estado vazio pela interface
e comparar GET /api/proposals, /api/analyses e /api/weekly-reviews com SQLite.
Para testar decisões, usar fixtures sintéticas e os cenários existentes de
`tests/test_planning.py`, `tests/test_coach_review.py` e `tests/test_weekly.py`.
Confirme os nomes desses arquivos no checkout antes de executá-los.
Esses testes não provam julgamento do Ollama nem cliques de aprovação.

Uma prova completa com modelo exige preparação explícita de perfil e histórico
fictícios, worker/modelo configurado no banco descartável e orçamento de tempo
separado. Clique para perguntar, aguarde resposta final ou erro e compare todas
as afirmações numéricas com consultas determinísticas. Registre modelo, duração,
resposta e tentativas. Não inicie Ollama silenciosamente na verificação padrão.

## Gotchas

O resultado da última revisão concluída fica visível; logs individuais ficam em
Analysis details, recolhidos por padrão. Falhas ficam em Reviews needing attention
e o erro técnico em Details, mantendo Retry review. O aviso de salvamento significa
fila criada, não análise bem-sucedida. Sem fixture de propostas e modelo real,
marcar esses fluxos como não executados. Nunca usar uma proposta inventada para
alterar a ficha pessoal. Falha do modelo e falha de persistência são distintas.

## Acompanhamento de intervenções

Use `tests/test_interventions.py` e os consumidores followups, planning, weekly e
review_protocol. A consulta `Acompanhar metas de 2026-10-01 a 2026-10-10` deve
retornar fatos calculados, meta aprovada, execuções, RIR zero/ausente separados e
o limite da comparação. Nenhuma consulta pode alterar ficha, proposta ou séries.
No banco descartável, prepare uma aprovação sintética conhecida, uma revisão
concluída sem mudança e uma falha. Confira resumo curto e detalhes fechados,
expansão da falha e Retry review. Recarregue e compare API e SQLite.

O script `tests/evaluate_interventions.py --model qwen3:4b --output NOVA_PASTA`
avalia oito casos com Ollama real em bancos temporários. Registra respostas brutas,
correções, versão e preservação de dados. Só execute com orçamento explícito de
modelo. Distinguir classificações corretas após feedback de acertos diretos e
de falhas bloqueadas; não reduzir a rubrica. Esse fluxo não demonstra eficácia
clínica, captura automática de respostas às perguntas nem mudanças sem aprovação.

## PPL-UL com quatro semanas

`tests/evaluate_ppl_ul.py --fixtures-only --output NOVA_PASTA` prepara seis históricos
de 20 treinos e confere as opções calculadas, sem modelo. O modo normal executa
cinco revisões por cenário com Ollama real; use `--scenarios improving --max-reviews 1`
para um piloto. Os bancos são descartáveis e não dependem de fitness.db.

Confira fixture, opções por exercício, limites do contexto, classificação de RIR,
preservação de treinos/fichas e ausência de aprovação. Não contar um resultado com
mensagem cortada como leitura do histórico completo. Os logs inválidos permanecem
identificados. Propostas de carga/reps são cálculos Python; manter o plano amplo
pode coexistir com propostas específicas. Aceitação técnica não demonstra eficácia
de uma mudança de volume ou descanso. Veja docs/public/PPL_UL_EVALUATION.md.

## Conversa verificada

Prepare a fixture do fluxo register-workout no banco descartável. Pela UI, pergunte
"Resuma os treinos de 2026-10-01 a 2026-10-07". Exija a identificação Calculated
from records, 1 treino, 2 séries e 18 repetições. Compare com SQLite. O modelo
escolhe consultas, mas sua prosa livre não é apresentada como fato verificado.
Pergunte sobre um período vazio e exija No records. As duas perguntas permanecem
visíveis enquanto Agent está aberto. Cada pergunta é independente; ao sair de Agent
o histórico local desaparece. Não afirmar memória de conversa persistente.
Testes em test_verified_conversation.py simulam respostas do modelo para verificar
rejeição de números inventados; distinguir esses testes de Ollama real na UI.

## Revisão semanal na interface

Weekly review usa os analysis_ids armazenados em cada semana para associar propostas.
Conferir período, totais e estado. Não duplicar o mesmo Proposal N em duas seções.
Aprovar uma proposta e rejeitar outra exclusivamente no banco descartável. Comparar
nextTargets antes/depois e exigir que sessions e work_sets permaneçam intactos.
Após reload, decisões persistem. Sem revisões, não há seção; sem propostas, não há
mensagem vazia de manutenção. Estado failed nunca deve aparecer como aprovação.

## Recuperação das análises

Use `tests/test_analysis_recovery.py` com banco temporário para verificar conexão
recusada, timeout, HTTP temporário, correção limitada e reinício. O relógio controlado
confere os intervalos de 60, 300 e 900 segundos sem esperar esses minutos de verdade.
Não execute repetição automática sobre o banco pessoal para testar.

Na instância descartável, prepare uma revisão semanal sintética com análise ligada.
Confira Retry in… para uma análise queued com prazo futuro. Prepare uma falha esgotada
e exija Needs attention e Retry review. Clique Retry review, compare o mesmo ID na API
com SQLite e exija status queued sem erro antigo. Processe com resposta controlada,
recarregue a interface e confira Completed. A revisão e análise não podem duplicar;
sessions, work_sets e a prescrição permanecem iguais até aprovação explícita.
As análises vinculadas também vêm no relatório semanal, sem depender do limite de
20 análises recentes. Falhas antigas sem causa aparecem para atenção, sem adivinhação.
Registre backend simulado quando não houver execução real do Ollama.

## Alternativas de volume e descanso

Execute `tests/test_intervention_options.py` para padrão, convenções, RIR zero,
seleção exata, recusa, acompanhamento e persistência com aprovação/reversão.
Execute `tests/evaluate_intervention_options.py --output outputs/NEW-DIRECTORY`
para quatro casos dirigidos no Ollama local, com bancos descartáveis.
Consulte `docs/public/INTERVENTION_OPTIONS.md` para critérios e limites.
Uma escolha pelo patch exato é diferente de escolher pelo ID; preserve esse dado
no relatório. Nenhum destes testes comprova eficácia fisiológica.
