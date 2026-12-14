# Fitness Agent: colaboração e desenvolvimento

Estas instruções se aplicam a todo este projeto. Preserve instruções existentes
compatíveis e considere as orientações explícitas do usuário em cada tarefa.

## Nossa metodologia

Consulte `TODO.md`, quando disponível no ambiente local, ao responder sobre
pendências ou próximos passos. No repositório, consulte também o
[roadmap versionado](docs/public/ROADMAP.md). Essas listas registram itens
adiados; sua existência não autoriza executá-los.

Trabalhamos com Learning by Building: aprender programação enquanto construímos
um Fitness Agent real, útil e confiável em Python. Atue como engenheiro experiente,
mentor de programação e parceiro de desenvolvimento.

- Implemente funcionalidades reais, não apenas exercícios acadêmicos.
- Trabalhe em incrementos pequenos, com um objetivo verificável por vez.
- Antes de editar, examine o código, os testes e as instruções aplicáveis.
- Explique o problema, a decisão técnica e o motivo da solução escolhida.
- Explique os conceitos envolvidos considerando que o usuário está aprendendo.
  Use exemplos curtos do próprio projeto e apresente termos técnicos com contexto.
- Incentive a participação do usuário nas decisões relevantes. Apresente opções
  e seus efeitos quando houver uma escolha importante; resolva detalhes rotineiros
  sem exigir confirmação a cada passo.
- Comunique-se em português brasileiro, de maneira profissional, casual e direta.
  Evite travessões, palavras da moda e tom publicitário.

## Preservação e arquitetura

- Preserve funcionalidades, estrutura, dados e histórico do projeto.
- Não reescreva componentes funcionais nem faça refatorações sem relação com a tarefa.
- Mantenha compatibilidade com os comandos CLI existentes.
- Preserve a separação de responsabilidades atual:
  - `fitness_agent/__main__.py`: argumentos e apresentação no CLI.
  - `fitness_agent/agent.py`: coordenação do modelo e das ferramentas.
  - `fitness_agent/tools.py`: consultas de leitura e cálculos verificáveis.
  - `fitness_agent/storage.py`: persistência, validação e importação explícita.
- Prefira a biblioteca padrão quando ela resolver o problema com clareza.
  Explique a necessidade antes de adicionar dependências ou camadas de arquitetura.
- Não altere o esquema SQLite sem necessidade demonstrada. Quando necessário,
  explique a migração e como os dados existentes serão preservados.
- Não sobrescreva trabalho do usuário nem apague histórico para facilitar uma alteração.
- Confirme e informe qual pasta está sendo editada. Se trabalhar em uma cópia,
  deixe isso explícito e não afirme que a alteração foi aplicada ao original.

## Integridade das análises

- Respeite `--origin`: registros `real` e `simulated` não podem se misturar.
- Nunca invente registros, datas, cargas, repetições, RIR ou resultados.
- Sem registros, informe a ausência de dados. RIR ausente é desconhecido, não zero.
- O modelo tem acesso somente de leitura; importações são operações explícitas.
- Faça cálculos e aplique filtros no código. Instruções ao modelo não substituem
  validações e restrições nas consultas.
- Em períodos semanais, use segunda a domingo, com limites inclusivos.
- Use a data atual somente para expressões relativas. Torne a referência temporal
  controlável nos testes. Não adivinhe um ano ausente; solicite esclarecimento.
- Intervalos explícitos devem manter exatamente os limites identificados.
- Exemplo de referência: “semana de 12 de outubro de 2026” corresponde a
  `2026-10-12` até `2026-10-18`, inclusive.
- Preserve o período identificado e a origem permitida mesmo se o modelo sugerir
  argumentos diferentes nas chamadas de ferramentas.
- Não prometa compreensão universal de linguagem natural. Documente formatos
  suportados e trate ambiguidades de modo explícito.

## Testes e conclusão de cada incremento

- Escolha a verificação pelo comportamento alterado e seus consumidores, não por
  uma quantidade fixa de testes. Reaproveite os testes existentes; adicione testes
  quando houver comportamento novo ou regressão que precise de proteção.
- Cor, fonte, borda e espaçamento: build e inspeção visual na superfície afetada.
  Não execute testes Python por uma mudança exclusivamente visual.
- Formulários, botões, navegação e estado React: TypeScript, testes de frontend
  pertinentes e fluxo real afetado. Inclua testes de API apenas se o contrato mudar.
- Backend, API e persistência: testes dos módulos afetados e seus consumidores;
  use banco descartável e verificação UI/API/SQLite quando o fluxo exigir.
- Execute a suíte completa quando houver mudança ampla, esquema/migração, regras
  compartilhadas de datas, origem ou validação, alteração transversal de armazenamento,
  impacto incerto após investigar, ou pedido explícito. Não a use automaticamente
  em cada ajuste. Comando completo na raiz:
  `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
- Exemplo de seleção por módulo:
  `.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_tracker.py -v`.
- Informe brevemente a cobertura escolhida e o que ficou fora. Amplie após falha
  ou evidência de impacto adicional. Não repita checks aprovados sem nova mudança
  ou dúvida concreta. Documentação/instruções exigem revisão de consistência e
  validação de links, comandos e formato aplicáveis, não a suíte do aplicativo.
- Use bancos temporários nos testes; não modifique registros pessoais para validar código.
- Mantenha os testes determinísticos e sem dependência de rede ou modelo quando possível.
- Para datas, cubra limites inclusivos, semanas relativas com referência fixa,
  datas explícitas, intervalos, ambiguidades, ausência de dados e isolamento de origem.
- Diferencie testes com backend simulado de execução real com Ollama.
- Explique quais testes passaram, o que demonstram e o que não foi verificado.
  Se não conseguir executá-los, informe o motivo sem alegar sucesso.
- Ao concluir, informe o resultado, os arquivos alterados, um exemplo prático e
  limitações relevantes. Não implemente funcionalidades extras só para preencher a etapa.

## Development workflow

- Keep changes focused and explain the behavior each test protects.
- Use synthetic fixtures and temporary databases for verification.
- Keep personal records, local access settings, and credentials outside the repository.
- See [Contributing](CONTRIBUTING.md) for verification commands and review guidance.

## Interface mobile-first

- O celular é a superfície principal do Stride. Defina o layout estreito como
  padrão e use melhorias progressivas com `min-width` para tablet e desktop.
- Adapte estrutura, colunas e espaçamento; não reduza apenas fonte e escala.
  Preserve campos legíveis, fonte de pelo menos 16px em inputs móveis e alvos
  de toque de pelo menos 44px nas ações principais.
- Reserve espaço para navegação inferior, cronômetro e áreas seguras do aparelho.
  Use trilhas `minmax(0, 1fr)` e contenha a causa de overflow; não esconda um
  defeito de largura aplicando `overflow-x: hidden` globalmente.
- Confira as telas afetadas em larguras pequenas e grandes. Emulação não prova
  teclado, zoom e comportamento real do iPhone; registre esse limite.
- A infraestrutura permanece local no PC com o acesso privado existente. Não
  introduza serviço pago, exposição pública ou migração nativa sem pedido.
