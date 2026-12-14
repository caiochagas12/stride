# Progressão por exercício

Visualizar os valores registrados por exercício e sessão.

## Sub-features

- `select`: escolher exercício.
- `metric`: alternar maior carga, repetições totais e volume (kg × reps).
- Peso corporal e cintura com unidades, datas e tabela de registros.
- Add measurement abre o formulário. Datas e valores continuam explícitos.
- `empty`: ausência de registros não vira progresso inventado.

## How to get to it (user POV)

Botão Progress na navegação. Selecione o exercício e a métrica nos controles
visíveis. Leia o AX atual para os nomes exatos dos seletores.

## Driving it with CUA e control.py

Preconditions: instância descartável com duas sessões comparáveis feitas pela UI.
O cenário register-workout tem somente uma sessão; não prova evolução.

- Sem dados: Progress deve mostrar ausência de registros para o exercício.
- Com dados: escolher o exercício presente; comparar pontos, datas e valores
  exibidos com `snapshot` e consulta SQL somente leitura.
- Alternar métrica: confirmar que título, unidade e valores mudam conforme os registros.
- Verificar 320 e 390px sem overflow; campos de medida com fonte de pelo menos 16px.
- Registrar peso com vírgula pelo formulário; confirmar API/SQLite e reload.
- Um ponto não deve gerar curva ou tendência fictícia; estados vazios são curtos.
- Convenções distintas: criar cenário separado antes de afirmar isolamento.

## Gotchas

A receita é um mapa, não uma declaração de aprovação. Registrar evidências por execução. Testes de seletores em
`frontend/scripts/test-training.mjs` conferem cálculos, mas não provam o gráfico
renderizado. Não chamar uma sessão isolada de evolução comprovada.
