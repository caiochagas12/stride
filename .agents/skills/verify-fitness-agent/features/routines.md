# Fichas de treino

Organizar exercícios e prescrições futuras sem modificar séries já realizadas.

## Sub-features

- `create`: nova ficha com exercícios e séries planejadas.
- `log`: sessão baseada na ficha.
- `edit`: alterar prescrição futura.
- `delete`: excluir ficha preservando treinos realizados.

## How to get to it (user POV)

Meu treino > Create routine ou Create your first routine. Em uma ficha existente,
Iniciar treino e o menu “Opções de <nome>”, com Editar ficha e Excluir ficha. Confirme os rótulos no AX atual.

## Driving it with CUA e control.py

Preconditions: instância descartável. Esta receita não tem helper de navegador completo.

- Criar: preencher Workout name e adicionar exercício; Save routine. `snapshot`
  deve mostrar a ficha, mas nenhuma sessão nova.
- Registrar: Iniciar treino; preencher valores realizados e Send. Conferir IDs de
  ficha e sessão no snapshot e SQLite somente leitura.
- Editar: menu Opções de <nome> > Editar ficha; alterar prescrição e salvar. O histórico realizado deve
  permanecer exatamente igual no snapshot anterior e posterior.
- Excluir: menu Opções de <nome> > Excluir ficha; observar a confirmação antes de aceitar. A ficha deve
  desaparecer, mas sessão e séries realizadas devem permanecer após reload.

## Gotchas

Mapeado pelo código, não executado nesta entrega. Não usar esta receita na ficha
pessoal. `tests/test_tracker.py` cobre preservação de sessões ao remover ficha,
mas não substitui esta prova pela UI. A exclusão da fixture é autorizada somente
na instância descartável explicitamente criada para a verificação.

- Conferir vínculo legado: sessão sem routineId e ficha de nome completo único devem aparecer associadas. Nomes ambíguos ou IDs existentes não devem ser reassociados. A receita exige fixture separada, nunca o banco pessoal.
- Cards têm altura igual e lista com cinco linhas visíveis. Mais exercícios exigem rolagem interna; seta desaparece no fim. Barra aparece em hover/foco. Conferir também no viewport alvo antes de declarar prova mobile.
