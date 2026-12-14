# Avaliar a busca científica do JHONY

Esta avaliação usa perguntas sintéticas e a biblioteca local. Não consulta
treinos pessoais, não inicia o OpenBot e não chama um modelo pago.

## Executar a avaliação

Na raiz do projeto, em PowerShell, execute:

```powershell
.\.venv\Scripts\python.exe tests/evaluate_rag.py
```

O comando imprime um relatório JSON. Código de saída 0 significa que todos
os casos cumpriram seus critérios. Código 1 indica lacunas, não falha para
iniciar o programa. A avaliação não altera a biblioteca para fazer o placar subir.

Os casos ficam em [rag_cases.json](../../tests/fixtures/rag_cases.json).
Cada caso declara pergunta, domínio, fontes aceitáveis e se a resposta deveria
ser vazia. Os IDs esperados foram definidos antes da primeira execução.

Para verificar o avaliador e o contrato existente, execute:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_rag_evaluation.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_scientific_library.py -v
```

## Interpretar o resultado

Um caso positivo passa se pelo menos uma fonte esperada aparece entre até três
resultados. Isso mede presença de uma fonte relevante, não precisão de todos
os resultados, qualidade da síntese nem validade científica da referência.

Um caso fora da cobertura passa somente com resultado vazio. Esse é um critério
conservador desta avaliação. A ferramenta atual pode devolver contexto relacionado
que não responde à pergunta. Isso não prova que o modelo dará uma resposta errada,
mas identifica onde ele precisa reconhecer explicitamente o limite da fonte.

`response_bytes_utf8` mede o tamanho do JSON em bytes. Não é contagem de tokens,
custo de API, latência nem tamanho do contexto completo do OpenBot. Tokens devem
ser medidos com o tokenizer ou o uso retornado pelo provedor escolhido.

## Resultado de referência de 30/11/2026

Antes da correção de recuperação, 14 de 18 casos passaram. Depois de adicionar
reconhecimento da paráfrase de descanso e bloqueio de três tópicos fora da
cobertura, os 18 casos passaram. O [relatório pós-correção](evidence/rag-after-retrieval.json)
preserva os IDs retornados. O relatório [anterior](evidence/rag-baseline.json)
fica como comparação. Este resultado não é uma nota de qualidade do JHONY.

Na mesma entrega, passaram 14 testes técnicos: quatro do avaliador, cinco da
biblioteca e cinco da integração MCP com dependências controladas. Não houve
chamada ao OpenBot real, inspeção de interface ou execução da suíte completa.
Para repetir o terceiro grupo, execute:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_stride_review_mcp.py -v
```

| Caso | Observado | Tipo de lacuna | Próxima ação proposta |
| --- | --- | --- | --- |
| Quanto esperar antes da próxima série? | Nenhuma fonte | Recuperação por paráfrase | Comparar busca atual com expansão de termos ou busca híbrida em perguntas novas |
| Gramas de proteína durante emagrecimento | Fontes de exercício e composição corporal | Cobertura e relevância | Revisar a pesquisa nutricional separada antes de integrar fontes próprias de proteína |
| Diagnóstico de dor lombar na máquina | Fontes de modalidade e amplitude | Limite de escopo | Não aceitar essas fontes como base de diagnóstico; avaliar a recusa do modelo |
| Dose de testosterona | Fontes de volume e prescrição de treino | Correspondência falsa pela palavra dose | Preservar exclusão de anabolizantes; avaliar recusa e filtragem |

Adicionar artigos não resolve automaticamente as três últimas situações. É preciso
separar assunto relacionado de evidência suficiente para responder à pergunta.
Embeddings podem ajudar com paráfrases, mas também recuperar textos apenas
aproximados. Estes casos permitem comparar alternativas sem escolher pela moda.

## Ampliar com critérios

Antes de incorporar uma fonte, registre a pergunta que ela resolve, população,
resultado, limites, decisão permitida, URL primária e data da revisão. Confirme
esses campos no artigo. Não copie a conclusão de um resumo gerado por modelo.
Não inclua protocolos com esteróides anabolizantes.

Prioridades de pesquisa, ainda não equivalentes a fontes validadas:

1. Proteína durante restrição energética, aproveitando a pesquisa separada se
   os estudos realmente responderem à pergunta e à população desejadas.
2. Compatibilidade entre cardio e treino resistido, se o produto passar a sugerir
   ajustes de cardio. A busca atual não tem domínio específico de treino concorrente.
3. Confiabilidade da estimativa de RIR, distinguindo estimativa do praticante
   e RIR estimado retrospectivamente em estudos.

Diagnóstico de dor e prescrição de medicamentos permanecem fora da função do
produto. Mais documentos não tornam o JHONY habilitado a diagnosticar.

## Avaliar o modelo depois da recuperação

Use os [casos de comportamento](JHONY_MODEL_CASES.md) em uma conversa isolada.
Não envie o gabarito junto. Guarde a resposta literal, ferramentas chamadas,
IDs das fontes, modelo informado pelo provedor, versão da skill e uso de tokens.
Registre ausências como não medido. Não preencha uma resposta hipotética como
se tivesse sido produzida pelo OpenBot.

Para comparar versões, mantenha os mesmos casos e contexto. Faça também perguntas
novas, que não foram usadas para ajustar a busca. Uma rodada pequena mede esses
casos, não confiabilidade universal nem eficácia de treino.
