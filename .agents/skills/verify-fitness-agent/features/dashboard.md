# Dashboard resumido

Workouts mostra Your overview antes das fichas, fora do treino em andamento.

## Fluxo

- Começar com instância descartável vazia. Body weight e Waist mostram No measurement,
  This week mostra zero treinos reais e não existe cartão de propostas pendentes.
- Preparar medidas e sessões sintéticas, mantendo origin real e simulated separados.
  Conferir última medida e variação desde a medida anterior com datas explícitas.
- Comparar contagem semanal com SQLite. Segunda a domingo inclusivos; registros futuros
  e simulated ficam fora da contagem. Não inferir meta ou eficácia do treino.
- Review N pending proposals deve abrir Agent e as propostas correspondentes.
- Falha de leitura deve mostrar Retry measurements, sem virar ausência de medidas.
  Corrigir somente a fixture descartável e testar recuperação pelo botão.
- Inspecionar 390 e 320px sem overflow. Restaurar viewport e encerrar instância.

## Evidências

Guardar fixture com valores esperados, screenshot e leitura API/SQLite. Os testes
puros de dashboard.ts ficam em frontend/tests/training.test.ts. A leitura do resumo
não pode alterar fichas, séries, medidas ou propostas.
