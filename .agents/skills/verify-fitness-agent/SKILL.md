---
name: verify-fitness-agent
description: Verificar o Stride do Fitness Agent pela interface real, API FastAPI e SQLite descartável. Use após desenvolver ou corrigir funcionalidades para verificar interface, respostas da API, persistência e tempos locais; inclui instância isolada, mapa extensível, evidências e encerramento.
---

# Verificar Fitness Agent

Trabalhe na raiz deste projeto, identificada por `fitness_agent/api.py` e `frontend/package.json`.
Use `.venv\Scripts\python.exe`. Os comandos abaixo são PowerShell executados na raiz.
Leia [o mapa de funcionalidades](features/README.md) e somente a receita correspondente ao pedido.
Esta skill verifica as funcionalidades implementadas. Não comprova funcionalidades futuras por antecipação.
Ao adicionar uma feature, acrescente uma receita ao mapa e execute o seu fluxo real.
Reaproveite os testes existentes antes de criar novos. Não confunda testes sem modelo com avaliação do Ollama.

## Selecionar cobertura

Leia as receitas afetadas e os consumidores do comportamento alterado. Para uma verificação
completa, percorra todos os arquivos indexados. Para uma alteração pequena, execute a receita
alterada e os fluxos que dependem dela. Registre cada fluxo como aprovado, reprovado,
bloqueado ou não executado. Mapeado não significa testado. Não esconda um defeito alterando a expectativa.

Cada fluxo precisa de entrada controlada, ação real, resultado observável e efeito esperado
na API/SQLite. Uma resposta 200 ou um build não substitui os valores e efeitos esperados.
Use [a receita de medições](features/response-times.md) para tempos e
[o modelo de nova feature](references/new-feature.md) para ampliar o mapa.

## Launch

Para fluxos do aplicativo, confirme o build atual com o Node disponível.
Use Node.js no PATH e substitua ABSOLUTE_PROJECT_PATH pela pasta absoluta deste checkout no exemplo de importação. Os comandos abaixo são opções de verificação; selecione os necessários conforme
o impacto em AGENTS.md, sem repetir testes aprovados no mesmo build. Neste computador:

```powershell
# Na pasta frontend:
node scripts/test-training.mjs
node node_modules/typescript/bin/tsc --noEmit
node node_modules/vite/bin/vite.js build

# De volta à raiz:
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py start
```

`start` cria `.verification-runs/run-<id>`, um banco vazio em `scratch`, uma porta livre
em 127.0.0.1 e o processo de teste. Retorna JSON com `run` e `url`. Guarde ambos.
Não use a porta da instância pessoal, não copie `fitness.db` e não use dados do usuário.
Não passe um banco externo. O helper não oferece essa opção.
O readiness confere identidade da instância, build, token, API e estado vazio.
Somente abra o navegador após `start` concluir. O `AnalysisWorker` fica desligado.
O contrato de produção usa `origin=real` no formulário; a fixture é fictícia e fica
exclusivamente no banco descartável, sem importação para o banco pessoal.

## Doctor

```powershell
$verificationRun = 'CAMINHO_ABSOLUTO_RETORNADO_POR_START'
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py doctor --run $verificationRun
```

O marcador `CAMINHO_ABSOLUTO_RETORNADO_POR_START` é uma variável de execução,
não um caminho fixo. Use literalmente o `run` retornado pelo helper.
`doctor` é somente leitura na aplicação. Registra seu diagnóstico em `evidence/doctor.json`.
Exige o cabeçalho exclusivo `X-Verification-Instance`, evitando dirigir outro servidor.
Se falhar, leia `server.log`; não aponte o teste para o servidor pessoal.

## Drive

A superfície principal é o navegador, controlado por `mcp__cua_repl`. Não substitua
o clique em Send por um POST manual ou por uma inserção no banco.
Inicialize/vincule a aba conforme a documentação do CUA e use a URL retornada por `start`.
No REPL do CUA, importe o helper abaixo pelo caminho absoluto e execute as etapas abaixo:

```javascript
let flow = await import('file:///ABSOLUTE_PROJECT_PATH/.agents/skills/verify-fitness-agent/scripts/browser-flow.mjs');
let run = 'CAMINHO_ABSOLUTO_RETORNADO_POR_START';
await flow.fillWorkout(verifyTab, run);
// Capture o snapshot API "before" pelo control.py antes do envio.
await flow.recoverBeforeSending(verifyTab, run);
// Confirme pelo snapshot que retomar não criou sessões no backend.
await flow.measureStep(verifyTab, run, 'save-workout', () => flow.submitWorkout(verifyTab, run));
await flow.measureStep(verifyTab, run, 'reload-history', () => flow.reloadAndInspect(verifyTab, run));
```

`verifyTab` é a aba CUA criada nesta execução, não uma aba pessoal existente.
Se algum seletor deixar de existir, observe o AX atual e confira o código. Não
force o sucesso usando estado interno do React. Não enfraqueça os valores esperados.
Depois execute `verify` para conferir SQLite e API independentemente da interface.

## Evidence

```powershell
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py snapshot --run $verificationRun --name before
# Após Send e reload:
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py verify --run $verificationRun
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py snapshot --run $verificationRun --name after-reload
```

As provas permanecem em `$verificationRun/evidence`:
`before.json` vazio, screenshots e árvores AX antes do envio, após o envio e após
reload, `after-reload.json`, `sqlite-proof.json` e `cleanup.json`.
Inspecione as imagens. A captura após reload precisa mostrar as duas séries no
detalhe, com RIR 0 e RIR ausente distintos. Apresente uma imagem e o relatório ao usuário.
Não registre o token local nas provas. O helper compara os valores exatos, não só contagens.

## Medir respostas

Depois do fluxo e de `verify`, use o `run` retornado por `start`:

```powershell
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/measure.py --run $verificationRun --samples 5
```

O resultado fica em `evidence/http-timing.json`. São seis GETs locais, cinco amostras
por rota, com leitura do corpo e validação básica do formato e da identidade.
Sem `--max-ms`, o relatório mede, mas não aprova velocidade. Um limite acordado para
o cenário pode ser passado por `--max-ms`; qualquer erro ou amostra acima dele reprova.
Não execute escritas repetidas para medir sem verificar idempotência e efeitos.

`measureStep` registra duração e falhas em `timing-<nome>.json`. O callback precisa
aguardar e afirmar o resultado esperado. Tempo de automação CUA está incluído;
`submitWorkout` também captura a prova. Não rotule esse tempo como renderização pura
ou latência isolada do POST. A prova SQLite continua obrigatória após a mensagem de sucesso.
Não sobrescreva nomes ao coletar várias amostras. Acrescente um número ao nome.

## Cleanup

Execute mesmo após falha. Feche somente a aba de teste que criou.

```powershell
.\.venv\Scripts\python.exe .agents/skills/verify-fitness-agent/scripts/control.py stop --run $verificationRun
```

`stop` solicita encerramento pelo arquivo exclusivo da execução. Aguarda o servidor
liberar o socket e só então remove `scratch`, incluindo SQLite descartável.
Preserva fixture, manifesto, log e provas. Não mata processos pelo nome.
Se a identidade divergir ou o encerramento falhar, pare e informe o erro; não
apague o banco ou finalize outro servidor. Confirme `cleanup.json` e que as provas
continuam disponíveis antes de declarar sucesso.

## Helpers e testes existentes

- `scripts/control.py --help`: start, doctor, snapshot, verify e stop. A opção interna
  `_serve` é utilizada exclusivamente pelo processo iniciado por start.
- `scripts/browser-flow.mjs`: preenchimento, envio, reload e `measureStep` via CUA, sem APIs de teste.
- `scripts/measure.py --run $verificationRun --samples 5`: leituras HTTP com identidade, formato e tempos. Opcional `--max-ms` aplica um limite por amostra.
- `tests/test_fastapi.py`: validação e contrato da API.
- `tests/test_tracker.py`: persistência e reinício, incluindo RIR desconhecido.
- `tests/test_workflow_evaluation.py`: usa `tests/evaluate_workflow.py` com modelo simulado.
- `tests/test_verification_control.py`: protege isolamento, comparação e limpeza do helper.

Selecione os testes pelo impacto conforme AGENTS.md. Não execute a suíte completa
para toda verificação. Para um módulo, por exemplo:
`.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_tracker.py -v`.
Execute a suíte completa apenas nos casos definidos em AGENTS.md ou por pedido explícito:
`.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.
Nos testes Python, defina TEMP e TMP para `.test-tmp`. Guarde o log completo em
arquivo e apresente contagem, resultado e falhas. Mudanças somente na documentação
da skill exigem revisão e validação de formato; alterações nos helpers exigem seus
testes específicos e uma execução real do caminho alterado.
Testes HTTP locais precisam de permissão para sockets. Registre resultado e limitações.
Não execute `evaluate_workflow.py` com Ollama real automaticamente neste fluxo.
Para atualizar as receitas após mudanças, use `$maintain-verification-skill`.

## Relatório e manutenção

Entregue o caminho das provas e uma imagem inspecionada, fluxos executados e não
executados, falhas, número de amostras, escopo dos tempos e limitações. Confirme
`cleanup.json` e a sobrevivência das provas. Sem limite definido, escreva
“tempos observados”, não “desempenho aprovado”.

Use `$maintain-verification-skill` para reconciliar o mapa e os helpers com o código
quando os fluxos mudarem. Não crie outra skill para cada botão; crie outra apenas
se a superfície ou o isolamento exigir um procedimento diferente.
