# Retry review: contexto atual e resumo histórico

## Causas observadas em 28/10/2026

O perfil pessoal informava quatro dias disponíveis, enquanto havia cinco fichas
PPL-UL. Uma análise antiga ainda continha nove fichas. Retry reenfileirava o
snapshot original, repetindo esses conflitos. O perfil também excluía Leg Press,
que estava numa ficha atual. O usuário confirmou cinco dias e permitiu Leg Press;
essas duas confirmações foram salvas em novas versões, preservando as anteriores.

Havia ainda conflito entre pedir ao modelo correção de um plano e proibir alterações
baseadas em sessão anterior ao último registro. Uma revisão retrospectiva não deve
se apresentar como avaliação atual da prescrição.

## Comportamento corrigido

- `retry_analysis` compara versão do perfil, fichas e agenda com o snapshot falho.
- Se o contexto não mudou, reenvia a mesma análise e preserva o limite de correção.
- Se mudou, usa o caminho existente de enqueue para gerar um snapshot atualizado,
  preservando o anterior como superseded e invalidando somente propostas pendentes.
- Numa revisão semanal, regenera a mesma chave de semana e seus vínculos de análises.
  Não cria outra semana para a mesma revisão nem reaplica decisões já aprovadas.
- A interface atualiza análises, semanas e propostas após Retry, além do fluxo SSE.
- Erros de disponibilidade mostram um motivo legível, com erro técnico em Details.

## Histórico versus decisão atual

Quando `session.date` é anterior a `latest_recorded_date`, o programa gera um
resumo somente dos fatos, com `review_scope=historical_records` e
`hypothesis_source=program_historical_records`. Não consulta o modelo nem gera
proposta de plano para esses registros antigos. `insufficient_data` nesse resultado
limita-se a decidir sobre o plano atual; não significa ausência dos registros.

A interface identifica esse escopo explicitamente. Não apresenta um resumo
histórico como decisão do modelo de manter a ficha. A fiscalização das propostas
sobre a sessão atual continua em vigor.

## Evidências

- 408 testes Python e 71 de frontend aprovados; TypeScript e build aprovados.
- Testes novos em `tests/test_retry_context.py` cobrem snapshot atualizado,
  preservação do anterior, mesma semana e histórico sem chamada ao modelo.
- Fluxo real de Retry no navegador em instância isolada, confirmação SQLite e
  conclusão com backend controlado. Evidência em
  `.verification-runs/run-6auyea1n/evidence/retry-completed.png`.
- Reprocessamento pessoal final: análises 31–36 concluídas como resumos históricos
  determinísticos e análise 37 concluída com o Ollama no contexto atualizado.
- Comparação de hashes preservou sessões, séries, fichas, agenda e medições.
  A única alteração entre os grupos protegidos foi a tabela versionada de perfil,
  conforme as confirmações do usuário. Nenhuma proposta foi aprovada pelo agente.

Isso não elimina a possibilidade de futuras respostas reprovadas. Nova tentativa
não garante acerto; o erro permanece visível se persistir, sem liberar alteração
não aprovada nem reduzir a fiscalização.
