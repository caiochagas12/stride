# Registro offline e sincronização

Use banco descartável e build atual. Prepare uma ficha fictícia e carregue o app
online uma vez. O worker de IA fica desligado. Não use a origem pessoal nem altere
a rede real do usuário para provocar falhas.

## Fluxo e provas

1. Interrompa a conexão da instância de teste. Preencha séries e toque Send.
   Exija Saved on this device. Waiting to sync. e nenhuma sessão no SQLite.
2. Reabra a página offline. Exija shell disponível, cópia das fichas e fila mantida.
   Prepare outro treino em data diferente e exija dois pendentes, sem sobrescrever.
3. Reconecte a instância e descarte uma resposta de POST depois de o backend salvar.
   Use um intermediário local exclusivo do teste. Ele não pode interceptar o serviço
   pessoal. Registre a perda de resposta e os POSTs aceitos, sem guardar tokens nos logs.
4. Espere a sincronização automática. Exija mesmo ID/conteúdo no reenvio, fila vazia
   após confirmação e recarga, duas sessões e somente as séries esperadas no SQLite.
   Compare carga, reps, RIR zero e RIR desconhecido. A análise não pode duplicar.
5. Faça uma rejeição HTTP definitiva em teste controlado e exija Needs attention,
   erro visível, dados preservados e Retry sync. Não apresentar HTTP400 como falta de rede.

A execução de 25/10 usou .test-tmp/offline-proxy.py e run-f5q31n03. O arquivo offline.flag
na pasta dessa execução fecha conexões sem encaminhar. drop-once.flag descarta uma
resposta de POST após o backend confirmar. proxy-stop.flag encerra o intermediário.
Esses marcadores são exclusivos da execução e nunca devem atingir o app pessoal.
Depois feche as abas e o intermediário, execute stop do helper e preserve evidence.

## Cobertura por código

Reaproveite frontend/tests/offline.test.ts e frontend/scripts/test-offline-shell.mjs.
O segundo exige build atual. Cobre cache do shell e arquivos carregados sob demanda,
fallback de navegação e exclusão de /api e POSTs. Não substitui o fluxo real.

Não cachear token ou resposta de API no service worker. Confirmar quota/armazenamento
indisponível com storage injetado. A fila só aceita addSession; não anunciar edição,
medidas ou conversa de IA offline. Sincronização ocorre com app aberto ou retomado,
não garantir tarefas em segundo plano no iPhone bloqueado ou navegador fechado.
