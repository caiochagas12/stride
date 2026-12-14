# JHONY: assistente de revisão de treinos

JHONY usa os registros do Stride para apoiar decisões sobre treino. Python calcula
e filtra os dados. O modelo interpreta um conjunto limitado de fatos e pode
consultar uma biblioteca científica. Propostas passam por validação e aprovação.

Este documento descreve o código inspecionado em 30/11/2026. Não certifica que
uma instalação externa está configurada ou funcionando neste momento.

## O problema que o projeto resolve

Um histórico crescente de séries é difícil de revisar manualmente. Enviar todo
esse histórico ao modelo também aumenta o contexto sem garantir boas decisões.
O projeto separa o registro do treino, os cálculos, a recuperação de evidência
e a interpretação. O objetivo é produzir sugestões rastreáveis e revisáveis.

## Fluxo de dados

```mermaid
flowchart TD
    A[Registro no Stride] --> B[API Python e SQLite]
    B --> C[Identificação do ciclo e histórico comparável limitado]
    C --> D[Notificação de ciclo para OpenBot]
    D --> E[JHONY consulta ferramentas MCP]
    F[Biblioteca científica curada] --> E
    E --> G[Modelo interpreta e devolve parecer]
    G --> H[Validação Python da importação]
    H --> I[Parecer na interface]
    H --> J[Propostas aguardam aprovação]
```

O fluxo OpenBot tem código próprio. O projeto também conserva o agente legado
com Ollama. Existência desse código não significa que Ollama seja necessário
para o fluxo OpenBot. O modelo configurado no OpenBot deve ser declarado na
demonstração, sem presumir Astra, DeepSeek ou outro a partir do nome JHONY.

## Mapa para quem vai ler o código

| Responsabilidade | Arquivo |
| --- | --- |
| Entrada HTTP | [api.py](../../fitness_agent/api.py) |
| Operações da aplicação | [api_service.py](../../fitness_agent/api_service.py) |
| Persistência do tracker | [tracker_storage.py](../../fitness_agent/tracker_storage.py) |
| Validação e persistência original | [storage.py](../../fitness_agent/storage.py) |
| Comparações de exercícios | [progression.py](../../fitness_agent/progression.py) |
| Contexto do ciclo para JHONY | [jhony_review.py](../../fitness_agent/jhony_review.py) |
| Notificação externa | [openbot_webhook.py](../../fitness_agent/openbot_webhook.py) |
| Ferramentas MCP de consulta e envio | [stride_review_mcp.py](../../scripts/stride_review_mcp.py) |
| Validação da resposta importada | [jhony_import.py](../../fitness_agent/jhony_import.py) |
| Fontes e recuperação | [scientific_library.py](../../fitness_agent/scientific_library.py) |
| Interface de registro | [WorkoutTracker.tsx](../../frontend/src/components/WorkoutTracker.tsx) |

As instruções da skill ativa no OpenBot ficam fora deste repositório. Este pacote
não afirma reproduzir essa configuração. Para uma demonstração reproduzível,
exporte posteriormente uma versão sanitizada das instruções e registre seu hash,
o modelo e a configuração de ferramentas. Não copie pastas pessoais inteiras.

## O que o RAG faz hoje

A biblioteca ativa contém 16 referências curadas com decisão permitida, população,
resultado, limitações e data de revisão. A busca usa termos e domínios, sem
embeddings e sem pesquisa aberta na internet durante a análise. O MCP retorna
até três fontes por padrão; a função aceita no máximo cinco.

São fichas de evidência, não 16 artigos completos dentro do prompt. A pesquisa
separada de perda de gordura não deve ser apresentada como automaticamente
integrada ao fluxo. Veja [a biblioteca](SCIENTIFIC_LIBRARY.md).

## Provas e limites

| Evidência | O que demonstra | O que não demonstra |
| --- | --- | --- |
| [Avaliação de recuperação](JHONY_RAG_EVALUATION.md) | Fontes retornadas para 18 perguntas fixas | Qualidade de resposta do modelo |
| [Casos do modelo](JHONY_MODEL_CASES.md) | Dez casos sintéticos, 10/10 nesta rodada Astra | Não prova confiabilidade futura nem eficácia de treino |
| Testes científicos e do avaliador | Contratos e cálculo do resultado | Exatidão clínica das fontes |
| [Demonstração isolada existente](PORTFOLIO_DEMO.md) | Procedimento com dados sintéticos | Execução nova ou validação do telefone nesta entrega |

O relatório inicial de recuperação registrou 14/18 casos aprovados. As quatro
lacunas estão documentadas, sem esconder falhas nem transformar teste de busca
em uma alegação de eficácia do agente.

## Apresentação curta para portfólio

> Construí o Stride e o JHONY para registrar treinos e apoiar sua revisão com IA.
> O sistema combina React, FastAPI, SQLite e ferramentas MCP. Os cálculos e filtros
> ficam em Python, enquanto o modelo interpreta dados limitados e consulta fontes
> científicas curadas. Criei avaliações reproduzíveis para identificar falhas de
> recuperação e critérios para julgar as respostas. O projeto inclui aprovação de
> propostas e separa histórico realizado de planejamento futuro.

Apresente também sua participação e o uso de IA no desenvolvimento. Explique uma
decisão que você entende, um erro encontrado e como o teste o revelou. Não declare
autoria manual de todo o código nem uma validação profissional que não aconteceu.

## Antes de publicar no GitHub

Use uma cópia limpa e dados sintéticos, conforme o [guia de demonstração](PORTFOLIO_DEMO.md).
Revise arquivos rastreados e histórico Git antes de tornar o repositório público.
Um `.gitignore` não remove segredos de commits antigos.

Não publique bancos pessoais, backups, `.env`, chaves, endereços privados,
conversas, capturas com dados reais ou configurações pessoais do OpenBot.
Execute e revise `scripts/check_repository_content.py` no preparo da publicação.
Esta entrega não realizou auditoria integral do histórico Git nem publicação.

O [roadmap](ROADMAP.md) conserva pendências do produto. Autenticação e isolamento
multiusuário, validação com pessoas e eficácia de treino não ficam resolvidos
por uma biblioteca maior ou por bons resultados em um conjunto de testes.
