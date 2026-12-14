# JHONY como assistente de decisão do personal

Status: proposta de produto para revisão. Não implementa acesso de vários alunos.
Direção definida pelo usuário em 28/10/2026.

## Objetivo

Ajudar o personal a revisar os registros de cada aluno e decidir o próximo passo.
O JHONY prepara fatos, cálculos, hipóteses e limitações. O personal decide a conduta.
O aluno usa o Stride para registrar a execução e consultar a prescrição aprovada.

O primeiro fluxo deve permitir abrir um aluno, entender uma sugestão, conferir as
fontes e aprovar, ajustar ou rejeitar. Não depende de um chat nem exige preencher
novamente dados já registrados.

## Fluxo proposto

```mermaid
flowchart TD
    A[Alunos com revisão pendente] --> B[Resumo do aluno e objetivo]
    B --> C[Sugestão do JHONY]
    C --> D[Conferir registros e incertezas]
    D --> E{Decisão do personal}
    E --> F[Aprovar sugestão]
    E --> G[Ajustar proposta]
    E --> H[Rejeitar sugestão]
    G --> I[Conferir novo antes e depois]
    I --> J[Confirmar ajuste do personal]
    F --> K[Atualizar prescrição futura]
    J --> K
    H --> L[Manter prescrição e registrar decisão]
    K --> M[Aluno registra próximas execuções]
    M --> N[JHONY prepara acompanhamento]
    N --> B
```

## Tela 1. Lista de alunos

A lista responde: quem precisa da minha atenção e por quê?

Cada item apresenta nome, objetivo resumido, último treino registrado, quantidade
de sugestões pendentes e um motivo concreto para abrir a revisão.

Estados distintos:

- Revisão pronta com sugestão pendente.
- Informação necessária para concluir uma revisão.
- Análise em processamento ou indisponível, sem parecer de treino.
- Sem mudança sugerida, acessível no histórico sem gerar alerta de ação.

A ordem inicial prioriza decisões pendentes e contexto necessário. Um treino
antigo não significa falta de adesão; mostrar a data, sem inventar a causa.
Não exibir logs técnicos, notas de risco ou pontuações de confiança inventadas.

## Tela 2. Resumo do aluno

Cabeçalho fixo de contexto: identidade do aluno, objetivo confirmado e período
analisado. Ficha atual e restrições confirmadas ficam disponíveis no mesmo contexto.
O rótulo do aluno deve permanecer visível durante a decisão.

A área principal mostra:

1. Sugestões que exigem decisão, com uma frase sobre o motivo.
2. Fatos relevantes de evolução e cobertura dos registros.
3. Intervenções aprovadas que aguardam acompanhamento.

Peso e cintura aparecem quando forem pertinentes ao objetivo. Dados ausentes
ficam como desconhecidos, sem obrigar o personal a preencher campos irrelevantes.
Detalhes do histórico ficam acessíveis sem ocupar a tela inteira.

## Tela 3. Revisão de uma sugestão

Ordem de leitura do cartão:

1. O que mudaria, com exercício, ficha e antes/depois.
2. Qual objetivo confirmado foi considerado.
3. Quais registros sustentam a hipótese, com datas e acesso às séries.
4. Qual comparação o Python calculou e o que ele excluiu por incompatibilidade.
5. O que permanece desconhecido e poderia mudar a decisão.
6. O que observar depois e quando revisar.
7. Ações Aprovar, Ajustar e Rejeitar.

A sugestão deve identificar a versão da ficha e do perfil usada na análise.
Se a ficha mudar enquanto o personal revisa, bloquear a aplicação da versão
antiga e mostrar o conflito. Não sobrescrever uma edição recente.

### Exemplo fictício de apresentação

Aluno fictício: Alex. Objetivo fictício: melhorar desempenho no treino de força.
Exercício: Lateral Raise, ficha A. Todos os números abaixo são ilustrativos.

| Registro | Carga por halter | Reps nas três séries | RIR |
| --- | --- | --- | --- |
| 05/10/2026 | 6 kg | 14 / 14 / 14 | 2 / 2 / 2 |
| 12/10/2026 | 6 kg | 14 / 14 / 14 | 2 / 2 / 2 |
| 19/10/2026 | 6 kg | 14 / 14 / 14 | 2 / 2 / 2 |

Prescrição fictícia: 3 séries, 12 a 20 reps, RIR 1 a 2, descanso de 90 segundos.
Mesma posição na ficha e mesma convenção de carga nas três datas.

**Sugestão do JHONY:** considerar experimentar 120 segundos de descanso planejado.
**Fato calculado:** 42 reps nas três exposições, sem mudança nas cargas ou no RIR registrado.
**Hipótese:** avaliar se o intervalo planejado maior se associa a melhor desempenho.
**Incerteza:** descanso realizado, técnica, dor e recuperação não foram medidos.
A estabilidade não prova que o descanso foi insuficiente ou que há um platô fisiológico.

**Depois da aprovação:** registrar as próximas execuções e revisar após duas datas
comparáveis. Mais reps sem piora do RIR pode apoiar manter o experimento. Queda
repetida pode motivar reconsideração; estabilidade pode motivar outra hipótese.
Sem confirmar execução ou com registros incompatíveis, o resultado é inconclusivo.
Nenhuma dessas condições altera automaticamente a prescrição.

## As três decisões

### Aprovar

Aplica exatamente a proposta exibida à prescrição futura, após conferir a versão
atual e a permissão do profissional sobre o aluno. Registra autor, horário,
antes/depois, evidências e critérios de acompanhamento. Preserva sessões concluídas.
Uma repetição do clique não deve aplicar duas vezes a mudança.

### Ajustar

Abre um editor curto com os valores da proposta. O personal altera os campos e
confere o novo antes/depois antes de confirmar. Solicitar uma justificativa curta
para preservar o contexto profissional que o JHONY pode desconhecer.

O resultado é identificado como decisão do personal. Não atribuir ao modelo uma
mudança que ele não propôs. Validar formato, identidade, permissões e versão;
distinguir as regras de elegibilidade da IA de uma decisão profissional explícita.
Não afirmar que o ajuste foi verificado pelo JHONY se não passou por essa análise.

### Rejeitar

Mantém a ficha e registra a rejeição. Um motivo curto pode ser opcional e ajuda a
entender a decisão, mas rejeitar não deve obrigar a uma conversa com o agente.
Não reapresentar uma proposta idêntica rejeitada como se fosse nova, sem novos fatos.

## Depois da decisão

Mostrar confirmação junto à ação, fechar o editor e retirar o cartão da fila
pendente. Preservar o acesso em Histórico de decisões.

A confirmação informa o que foi decidido e em qual aluno. Falha de conexão não
pode parecer aprovação. Ao reconectar, consultar o resultado da mesma operação
antes de tentar novamente.

O aluno vê a prescrição aprovada no próximo treino. Última carga executada e meta
aprovada continuam distintas. Nunca reescrever a execução passada para fazê-la
coincidir com a nova ficha.

## O que já existe e o que falta

| Capacidade | Situação observada no repositório | Uso no novo fluxo |
| --- | --- | --- |
| Registro, fichas e histórico | Existe no aplicativo pessoal | Preservar o fluxo do aluno |
| Revisões e propostas com aprovação/rejeição | Existe em WeeklyReviewSection e ProposalCard | Base da revisão do personal |
| Evidências e justificativa | Existem na revisão Python | Tornar acessíveis por sugestão |
| Alternativas e critérios de acompanhamento | Existem em intervention_options.py | Apresentar hipótese e limites |
| Lista de alunos e vínculo com personal | Não demonstrados como implementados | Construir antes do uso por profissionais |
| Isolamento de dados e permissões entre usuários | Pendência explícita no roadmap | Pré-requisito para vários alunos reais |
| Ajustar uma sugestão com autoria profissional | Proposta desta entrega | Implementar com confirmação e histórico |
| Eficácia real das intervenções | Não demonstrada pelos testes sintéticos | Avaliar com acompanhamento profissional |

## Ordem de implementação sugerida

1. Validar este fluxo com um personal usando apenas exemplos fictícios.
2. Definir as identidades de personal/aluno, vínculo, permissões e proprietário de
   cada registro. Revisar todas as consultas e operações que dependem desse vínculo.
3. Entregar uma fatia completa com um personal e um aluno fictícios: consultar,
   revisar, decidir e conferir a ficha futura, com testes de acesso indevido.
4. Acrescentar ajuste profissional e acompanhamento, mantendo a autoria e a versão.
5. Somente então preparar um piloto com registros reais de outros alunos.

Protótipo visual pode vir antes da autenticação, mas deve permanecer fictício.
Não simular isolamento real colocando apenas um seletor de aluno na interface.
A infraestrutura continua local e privada; não é necessário contratar serviço
ou migrar de banco para desenhar e verificar esse fluxo.

## Critérios de aceitação para a futura implementação

- O personal identifica aluno, objetivo, sugestão e incerteza sem abrir logs.
- Cada afirmação numérica aponta para registros do mesmo aluno e origem.
- Aprovar aplica o antes/depois exibido uma única vez e preserva o passado.
- Ajustar registra a autoria do profissional e exige confirmação do resultado.
- Rejeitar não altera a ficha.
- Versão desatualizada ou aluno sem permissão bloqueiam a operação.
- Falha de análise não é apresentada como recomendação de manter o treino.
- O acompanhamento separa resultado inconclusivo, execução e hipótese de eficácia.

## Limite desta entrega

Este documento é uma proposta de fluxo baseada no código consultado. Não cria
contas, migra dados nem implementa as telas. Não houve entrevista com um personal
nem teste de usabilidade. Esses pontos não podem ser declarados validados.
