# Mapa de verificação do Stride

Use instância descartável de control.py, worker desligado e build atual.
Cada receita declara pré-condições. Este índice é cobertura planejada de teste,
não uma declaração de que todos os fluxos foram executados.

| Receita | Superfície | Prova requerida |
|---|---|---|
| [Registrar treino](register-workout.md) | UI, API, SQLite | Envio, rascunho e reload; helper completo |
| [Treino no celular](live-workout.md) | UI mobile, rascunho e API | Campos, conclusão de séries e navegação |
| [Registro offline](offline-workout.md) | UI, cache local, API e SQLite | Queda de conexão, resposta perdida e sincronização sem duplicação |
| [Tipos de série e cardio](recording.md) | UI mobile, offline, API e SQLite | Classificação, grupos, cardio, sincronização única e totais |
| [Histórico](history.md) | UI, API, SQLite, clipboard | Detalhe, edição, cópia e repetição |
| [Fichas](routines.md) | UI, API, SQLite | Criar, iniciar, editar, excluir e preservar histórico |
| [Dashboard](dashboard.md) | UI, API e cálculos | Medidas, frequência semanal e propostas pendentes |
| [Nutrição](nutrition.md) | UI, API, SQLite e agente | Referência sem data, correção auditável, cintura comparável, alimentação, exportação e reload |
| [Equipamentos](equipment.md) | UI, API, SQLite e agente | Seleção, isolamento de cargas e persistência após reload |
| [Progressão](progress.md) | UI e cálculos | Pontos e métricas comparados aos registros |
| [Processamento em tempo real](analysis-observability.md) | UI, SSE, API e SQLite | Falha simulada, retry, fiscalização, replay e reload |
| [Agente](agent.md) | UI, API, modelo | Propostas/decisões e consultas; modelo real separado |
| [Consulta manual ao JHONY](jhony-review.md) | UI, API e SQLite | Copiar o pacote calculado e conferir o retorno sem alterar a ficha |
| [Respostas e tempos](response-times.md) | HTTP e UI | Amostras, erros e limites explícitos |

Os fluxos futuros usam [o modelo de expansão](../references/new-feature.md).
Ainda não implementados não podem ser aprovados. Não duplicar a skill a cada feature.
As evidências sobrevivem à limpeza em .verification-runs/run-*/evidence.
