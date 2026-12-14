# Histórico e edição de sessões

Consultar, copiar, editar e repetir sessões salvas.

## Sub-features

- `details`: valores de todas as séries e notas.
- `edit`: correção explícita do registro existente.
- `copy`: texto para clipboard.
- `repeat`: novo formulário baseado em sessão anterior.

## How to get to it (user POV)

Workout log > cartão do treino abre o detalhe. Copy workout existe no cartão e no
detalhe. Edit workout log e Log another workout like this ficam no detalhe.

## Driving it with CUA e control.py

Preconditions: registro fictício criado pela receita register-workout.

- Detalhe: selecionar por `View or edit <nome>, <YYYY-MM-DD>`. Conferir séries e data.
- Editar: Edit workout log; observar o formulário preenchido, alterar uma repetição,
  clicar Save changes; `snapshot` e consulta SQLite somente leitura devem confirmar
  a alteração no mesmo ID, sem sessão duplicada. O `verify` da fixture original
  deve falhar após essa alteração; isso é esperado, não modificar a fixture.
- Copiar: Copy session acessível pelo nome e data; comparar clipboard com as séries,
  modalidade, convenção de carga e descanso planejado quando houver uma ficha atual
  correspondente. Esse passo exige leitura do clipboard na aba de teste.
- Repetir: Log another workout like this abre uma nova sessão; cancelar não grava.

## Gotchas

Nesta entrega foram executados somente detalhe e reload. Não houve teste de
clipboard, edição ou repetição pela UI. Preserve evidências separadas quando os executar.
