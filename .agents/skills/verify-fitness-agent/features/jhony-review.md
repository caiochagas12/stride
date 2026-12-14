# Consulta manual ao JHONY

## Objetivo

Copiar os treinos reais da última semana registrada para uma conversa manual com o JHONY.
Copiar o contexto não chama o Ollama nem grava dados. Depois, a resposta manual do JHONY
é conferida contra o SQLite. Ela pode criar apenas uma proposta pendente, nunca alterar ficha
ou metas sem aprovação.

## Pré-condições

- Instância descartável iniciada por `control.py start`.
- Pelo menos uma sessão real criada somente nessa instância de teste.
- A aba aberta é a URL retornada por `start`.

## Fluxo

1. Registre uma sessão pelo fluxo "Registrar treino".
2. Abra a aba Agent e clique em "Copy weekly review".
3. Confirme a mensagem "Week copied. Paste it into JHONY.".
4. Leia a área de transferência ou use a rota `GET /api/jhony-review` nessa mesma instância.
5. Confirme que o texto começa com `JHONY WEEKLY REVIEW DATA v1` e contém a semana, os treinos, as séries registradas, o equipamento, o descanso, a confirmação de cronômetro e o contrato de resposta.
6. Cole uma resposta humana seguida de um bloco `JHONY_WEEKLY_REVIEW_V1` que repita os totais calculados e escolha `maintain` sem mudanças.
7. Confirme “Conferido, sem mudanças.”. Recarregue e confirme que a mensagem permanece.
8. Cole o mesmo bloco alterando, por exemplo, `working_sets`. Confirme “Erro: este dado não bate com o histórico” e compare SQLite: nenhuma nova análise ou proposta deve existir.
9. Em uma fixture que contenha uma proposta válida, confirme que a resposta aceita aparece como proposta pendente e que aprovar/rejeitar usa os botões já existentes.

## Resultado esperado

O pacote usa os treinos reais da semana da sessão mais recente. Se não houver sessão real,
a rota informa que é necessário registrar um treino real. A conferência só aceita o JSON
com os mesmos totais e período do SQLite. Uma proposta aceita fica pendente até decisão humana.

## Limite

Este fluxo confere estrutura e fatos registrados, não prova que a justificativa clínica é correta.
O texto humano não é tratado como dado. A resposta precisa trazer um único bloco JSON marcado como `json`.
