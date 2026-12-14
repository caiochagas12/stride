# Treino em andamento no celular

## Sub-features

- Campos de carga, repetições e RIR com alvos grandes e inputMode adequado.
- Concluir e desmarcar séries válidas. Alterar valores invalida a marcação anterior.
- Avanço automático somente ao marcar todas as séries do exercício como concluídas, sem enviar formulário.
- Marcadores persistidos no rascunho, ausentes no JSON canônico enviado à API.

## How to get to it (user POV)

Workouts > Start workout, numa ficha sintética da instância descartável.
Workout log > Log without a routine também abre uma sessão nova. Edição de ficha
ou sessão histórica não deve ganhar a interação de treino ao vivo.

## Driving it with CUA e control.py

Execute start/doctor e use viewport 390×844; verifique também 320px de largura.
Use fillWorkout de browser-flow.mjs para preencher a fixture de duas séries.
Não envie até conferir que os marcadores não criaram sessões na API.

- Labels de inputs continuam <exercício> set <n> weight/reps/RIR.
- Clique Complete Hammer curl set 1. Exija aria-pressed=true e progresso atualizado.
- Mude reps e exija retorno ao estado não concluído. Conclua de novo.
- RIR vazio é permitido, diferente de zero. Carga/reps inválidas não permitem concluir.
- Confira tamanho computado dos inputs >=48px, fonte >=16px e inputMode decimal
  para carga/RIR e numeric para repetições. Ausência de overflow horizontal.
- Acrescente outro exercício pelo Add exercise. Preencha carga, reps e RIR válidos
  de todas as séries do primeiro exercício. Sair do campo não deve avançar.
  Marque as séries uma a uma; somente a última marcação leva ao título do próximo
  exercício. RIR vazio é permitido e não impede concluir ou avançar.
  O botão Próximo exercício não existe. Anterior também foi removido. Não gerar POST.
- Retomar rascunho deve preservar completed e valores. Use fluxo de recuperação
  apenas em navegador capaz de confirmar a navegação; ver Gotchas.
- Envie a fixture canônica pelo Send, execute verify e reloadAndInspect. O SQLite
  deve manter cargas/reps/RIR. completed é estado do formulário, não coluna ou dado
  do treino enviado. Não excluir séries não marcadas do payload.
- Capture screenshots, árvore AX, snapshot API e provas SQL. Restaure viewport e stop.

## Gotchas

Teclado numérico é solicitado por inputMode; emulação desktop não comprova o teclado
real do Safari no iPhone. A marcação é uma ajuda local e não trava o envio das séries
preenchidas. Não confundir concluída no formulário com salva no backend.
O guard beforeunload pode bloquear reload automatizado durante um rascunho; não
remova a proteção para fazer o teste passar. Marque esse passo bloqueado se o driver
não conseguir confirmar a saída. Testes de local-workout cobrem persistência do dado,
mas não substituem a navegação real. O cronômetro foi acrescentado ao fluxo descrito abaixo. Registro offline é coberto em [Registro offline](offline-workout.md).


## Prescrição atual e execução

Prepare uma ficha sintética com nextTargets aprovado, por exemplo 40 kg × 10 e
40 kg × 8, RIR 1–2 e descanso 120s. A fixture é pré-condição de teste e deve ficar
apenas no banco descartável. Iniciar treino deve destacar essas metas e manter
carga/reps/RIR realizados vazios. Não usar último treino como carga planejada.
Sem nextTargets, mostrar faixa de reps e carga não definida, sem inventar peso.
O bloco de último treino não deve aparecer em sessão nova.

Execute séries diferentes da meta, envie pelo formulário e reabra o detalhe.
Confira que a API/SQLite e o histórico mostram os valores realizados, não 40 kg
por preenchimento automático. Verifique que a ficha preservou nextTargets.
Trocar prescrição futura não pode alterar sessões históricas. Testes relevantes
ficam em frontend/tests/training.test.ts; não requer suíte Python ampla se o
backend não mudou. Capture prescrição antes do envio e execução depois.

O número da série abre o menu Options for <exercício> set <n>. Remove set exclui a linha escolhida e preserva as restantes. Undo restaura valores e marcação da última remoção no rascunho atual. Última série não pode ser removida. Não há confirmação nativa; verificar restauração mesmo após editar outra série.


## Carga mantida e referência inicial

Sem nextTargets aprovado, a ficha pode apresentar loadReference derivado de uma
sessão real compatível. Preparar fixture com ficha, sessão e convenção conhecida;
confirmar carga por série, fonte e data. Campos realizados continuam vazios.
Uma nova execução compatível atualiza a referência quando não há meta aprovada.
nextTargets continua prioritário e não é substituído pelo resultado mais recente.
Não converter reps executadas em metas; manter a faixa prescrita da ficha.

Conferir isolamento por ficha, exercício e convenção conhecida. Origem simulated,
convenção desconhecida/diferente, exercícios duplicados ou séries insuficientes
não podem originar carga de referência. Nunca transferir peso de barra+anilhas
para anilhas sem barra. A referência é derivada na leitura e não uma alteração
silenciosa de prescrição aprovada. Atualizar ficha não deve persistir loadReference
fornecido pelo cliente. Conferir histórico e payload da ficha antes/depois.

## Navegação no telefone

Em 390×844 e 320px de largura, conferir quatro abas inferiores, alvos de toque
de pelo menos 44px, aba ativa e ausência de rolagem horizontal. A barra não pode
encobrir Send nem o último campo no final. Navegar durante o treino deve preservar
o fluxo de guardar/retomar o rascunho. Emulação Chrome não comprova teclado nem
safe area do Safari. Conferir desktop sem barra inferior.

## Cronômetro de descanso

Prepare uma ficha fictícia no banco descartável com dois exercícios. Use descanso
120s no primeiro e 3s no segundo, apenas para verificar a expiração sem esperar minutos.
Preencher carga/reps não deve iniciar o relógio. Marcar uma série válida, inclusive
com RIR vazio, inicia o descanso prescrito. Outra marcação substitui a contagem.
Desmarcar não inicia nem reinicia o cronômetro. Descanso ausente não inventa duração.

Confira Rest timer, o nome do exercício, a contagem e Skip rest. A última marcação
do exercício mantém o avanço automático e o relógio visível. Em 390px e 320px,
exija ausência de excesso horizontal, botão com pelo menos 44px e espaço para Send.
Em zero, exija Rest complete, 0:00 e Dismiss. Não há som ou notificação de sistema.

Reabra o documento, escolha Resume workout e confirme que o relógio mostra o tempo
restante, sem reiniciar a duração. Se beforeunload impedir reload, use uma nova página
da mesma instância e registre a diferença. Não remova a proteção para fazer o teste passar.
Após Send bem-sucedido, exija ausência do cronômetro e compare os valores na API/SQLite.
restTimer fica no rascunho local e não é um registro de descanso realizado no backend.
Erros de envio devem preservar o rascunho e o relógio. Não duplique a mesma ficha/data
para preparar o teste de sucesso; use outra data fictícia autorizada na instância.
Testes determinísticos de prazo e recuperação ficam em frontend/tests/training.test.ts.
