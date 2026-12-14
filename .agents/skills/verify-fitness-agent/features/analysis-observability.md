# Processamento observável do agente

Use a instância descartável de `control.py start`, sem worker real.
A demonstração usa respostas simuladas. Não avalia a qualidade do Ollama instalado.

1. Preencha e envie a fixture pelo navegador, usando `browser-flow.mjs`.
2. Execute `control.py verify` antes de processar a fila. Essa receita existente exige análise `queued`.
3. Abra Agent. Confirme Agent processing, Live, identificação da análise e Queued.
4. Execute `.\.venv\Scripts\python.exe scripts/demo_analysis_observability.py $verificationRun`.
5. Crie `demo-fail` no diretório da execução. Aguarde `demo-waiting-ready` e confirme Waiting for Ollama sem F5.
6. Crie `demo-recover`. O relógio injetado avança 61 segundos apenas no teste. Aguarde `demo-recovered-ready`.
7. Confirme Review rejected, nova solicitação, Review verified e resultado visível. Sem objetivo confirmado, o resultado esperado é insuficiência de dados.
8. Recarregue e abra Agent. A mesma análise deve preservar eventos e resultado.
9. Confira API e SQLite. Exija um treino, duas séries com os mesmos valores, uma análise com o mesmo ID e zero propostas neste cenário.
10. Abra GET `/api/analyses/events` com Last-Event-ID do último evento da falha. Exija somente eventos posteriores, uma vez cada, ordenados pelo ID.
11. Salve capturas e relatório. Encerre com `control.py stop` antes de outro build.

Não use o verificador de fila parada depois de processar a análise. Ele deve continuar reprovando `completed` quando o fluxo solicitado for somente persistência sem execução.

## Evidência desta implementação

`.verification-runs/run-em3z44hd/evidence/observability-proof.json` contém 13 checks aprovados, incluindo as sete verificações de dados reaproveitadas e o replay HTTP.
`waiting-for-ollama.png`, `recovered-verified.png` e `recovered-mobile.png` mostram a interface real em navegador desktop e viewport mobile. O iPhone físico não foi verificado.

## Verificações selecionadas

`tests/test_analysis_events.py` cobre eventos, migração aditiva, reconexão, cursor, desconexão e transporte HTTP. Use a suíte completa ao alterar esquema. Para frontend, execute testes pertinentes, TypeScript e build.

Explicação da arquitetura em [Architecture](../../../../docs/public/ARCHITECTURE.md).
