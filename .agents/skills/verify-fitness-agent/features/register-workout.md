# Registrar treino

Salvar séries pelo formulário e recuperá-las após recarregar a página.

## Sub-features

- `without-routine`: sessão sem ficha cadastrada.
- `save`: Send grava séries e coloca análise na fila.
- `reload`: dados reaparecem após carregar a aplicação novamente.
- `rir`: zero registrado difere de não informado.

## How to get to it (user POV)

Workout log > Log without a routine. Com histórico vazio também existe Create workout.
Com ficha cadastrada, Meu treino > Iniciar treino é outra entrada, não coberta pelo
helper deste incremento. Não declarar essa entrada verificada pela sessão sem ficha.

## Driving it with CUA e control.py

Preconditions: `start` e `doctor` concluídos; zero sessões e fichas. Use `fixture.json`.

- `fillWorkout`: Workout log > Log without a routine; nome `VERIFICATION ONLY - UI persistence`,
  data 2026-10-01; Add exercise > Hammer curl Biceps · Weight per dumbbell.
  Add another set cria a segunda série. Série 1 = 6.5 kg, 10 reps, RIR 0. Série 2 = 7 kg, 8 reps, RIR vazio.
- Antes de enviar: `snapshot --name before` deve mostrar zero sessões. Capture formulário.
- `recoverBeforeSending`: recarregar antes de Send, exigir a seção Treino em andamento,
  clicar Retomar treino e comparar cada campo, incluindo RIR 0 e RIR vazio.
  O snapshot da API deve continuar vazio. Rascunho local não é treino enviado.
- `submitWorkout`: clicar Send. Exigir `Workout saved. Automatic analysis queued in Agente.`
- `reloadAndInspect`: reload volta a My workouts; clicar Workout log, depois
  `View or edit VERIFICATION ONLY - UI persistence, 2026-10-01`.
  Exigir detalhe com `6.5 kg × 10 reps RIR 0` e `7 kg × 8 reps RIR —`.
- `verify`: exigir uma sessão e um exercício no SQLite; dois registros work_sets
  com cargas, repetições e RIR exatos. Análise fica queued, não completed.
- `stop`: encerrar a instância, remover o scratch e preservar provas.

## Gotchas

O formulário usa `origin=real` mesmo neste ensaio. O isolamento ocorre por banco e
porta, sem gravar simulações no banco pessoal. A data está dentro do passado permitido.
`RIR —` precisa corresponder a NULL no SQLite, nunca zero. Os nomes podem ser
normalizados pelo backend; compare valores e convenção. Reload não mantém a aba
Workout log selecionada; navegue novamente antes de procurar a sessão.


Se o reload durante o formulário não navegar, conferir o aviso beforeunload e o
estado do navegador. No ensaio de 21/10/2026, o navegador integrado manteve o
formulário aberto e não expôs diálogo ao driver; recuperar antes do envio ficou
bloqueado nessa superfície. Não contar o formulário ainda aberto como recuperação.
O envio e reload após salvar puderam ser executados. Registrar a limitação e
repetir a recuperação num navegador com controle de navegação disponível.
