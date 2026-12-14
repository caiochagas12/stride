# Respostas e tempos

## Sub-features

- HTTP local com cinco amostras por rota, falhas e mediana/mínimo/máximo.
- Ação de interface até resultado afirmado via measureStep.
- Limite opcional por amostra para um cenário previamente definido.

## How to get to it (user POV)

Salvar treino e abrir o detalhe após reload. GETs observados pelo helper são
health, state, history, analyses, proposals e weekly-reviews, em fitness_agent/api.py.

## Driving it with CUA e control.py

Execute doctor e o fluxo register-workout, incluindo verify. No CUA, envolva
submitWorkout e reloadAndInspect com measureStep como no SKILL.md.
Rode scripts/measure.py --run com o run retornado e --samples 5.
Examine http-timing.json, timing-save-workout.json e timing-reload-history.json.
Compare o snapshot e a prova SQLite com a fixture. O helper HTTP verifica
status/identidade/formato básico; a receita funcional verifica os fatos.

Ao comparar versões, mantenha dataset, build, máquina e cenário constantes,
alterne pelo menos cinco execuções por versão e registre carga concorrente.
Não declare melhoria com amostras que incluem erros ou sem controle suficiente.

## Gotchas

O teste padrão tem um treino, sem concorrência, pela interface local do PC.
Não representa rede móvel, Tailscale, uso prolongado nem Ollama. Relatório sem
--max-ms é observação, não aprovação de velocidade. Erros e timeouts reprovam
a funcionalidade; tempo curto de uma resposta inválida nunca conta como sucesso.
Tempos CUA incluem automação e capturas; não são métricas de render do navegador.
