# Adicionar uma funcionalidade ao mapa

Crie features/<nome>.md com os quatro H2 usados nas receitas existentes.
Registre os caminhos reais do código, entradas da UI/API, fixture necessária,
ação, valores esperados, efeitos persistidos e modo de limpeza.
Se não estiver implementada, marque planejada e não executável. Não invente seletores.

Para cada feature implementada:

1. Indexe o arquivo no README.
2. Reuse start/doctor/stop e um banco descartável.
3. Exercite cada entrada relevante por ações reais. Inclua vazio, sucesso e erro
   pertinentes, reload, repetição de envio e RIR desconhecido quando aplicável.
4. Afirme a resposta visível e os efeitos API/SQL. Backend simulado não prova Ollama.
5. Meça a operação aguardada com measureStep e/ou a rota apropriada. Defina um
   limite somente quando houver requisito ou baseline comparável.
6. Execute e salve antes/ação/depois, expectativas e resultado. Limpe a execução.

Modelo de relatório por fluxo:

- Feature e cenário.
- Estado aprovado, reprovado, bloqueado ou não executado.
- Entrada, ação, saída esperada e observada.
- Provas UI/API/SQLite e efeitos proibidos que foram conferidos.
- Tempo, unidade, amostras, limites e o que a medição inclui.
- Limitações e encerramento.

Fluxos de registro ao vivo, descanso, medidas corporais, fila offline e instalação
PWA só entram como verificáveis quando implementados. Crie suas fixtures e checks
junto do desenvolvimento. Esta skill não descobre automaticamente todas as falhas.
