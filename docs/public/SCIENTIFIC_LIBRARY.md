# Biblioteca científica do JHONY

O JHONY não pesquisa a internet durante uma revisão. Ele consulta somente as
fontes revisadas desta biblioteca pela ferramenta `search_training_evidence`.
O Python filtra pelo tipo de decisão e devolve no máximo cinco fontes. Isso
reduz o contexto enviado ao modelo e impede uma referência inventada ou usada
fora do assunto que ela realmente estudou.

Cada fonte declara:

- qual decisão do produto ela pode apoiar;
- quem foi estudado;
- qual resultado foi medido;
- o que ela não permite concluir;
- a data da última revisão humana.

O Python confere se a fonte escolhida cobre o tipo de mudança proposta. Por
exemplo, uma revisão sobre descanso não pode justificar uma mudança de RIR.

## Como uma fonte nova entra

1. Definir primeiro qual decisão real do produto precisa de apoio.
2. Ler a fonte e registrar população, resultado, limites e data de revisão.
3. Restringir a fonte aos domínios compatíveis.
4. Adicionar um teste que mostre uma decisão aceita e outra rejeitada quando a
   fonte não serve para ela.

Não adicionar uma fonte apenas porque parece interessante. A biblioteca não é
um buscador da internet e não torna a decisão individual automaticamente correta.

## Como a busca funciona

A ferramenta recebe uma dúvida, um domínio opcional e um limite entre uma e
cinco fontes. Ela procura apenas na biblioteca versionada e devolve população,
resultados, limitações e usos permitidos. O Stride continua responsável pelos
fatos do treino. A biblioteca científica serve somente para sustentar ou limitar
uma decisão de treinamento.

Domínios suportados: `set_rest`, `rir`, `volume`, `load_reps`, `split`,
`exercise_selection` e `body_goal`. Uma consulta sem correspondência retorna
uma lista vazia; ela não amplia a busca para a internet.

## Histórico explicável

Quando uma proposta é criada, ela guarda uma cópia completa apenas das fontes
que usou, mais a versão e a impressão digital da biblioteca. Se uma referência
for atualizada depois, a proposta antiga mantém o contexto científico que
existia quando foi apresentada.

As fontes vivem em `fitness_agent/scientific_library.py`. A cópia fica no campo
`reference_library` da proposta salva no SQLite.
