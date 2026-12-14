# Classificações de séries e cardio

Use o fluxo existente `frontend/scripts/test-e2e.mjs` em instância descartável.
As ações `recording` e `verify-recording` de `scripts/e2e_fixture.py` somente
aceitam o run controlado pela skill. Nunca apontar para o banco pessoal.

- Iniciar a ficha sintética de dois exercícios.
- Antes das séries, marcar Warm-up como Done e Preparation sets como Not done
  no primeiro exercício. No segundo, deixar Warm-up sem resposta e marcar
  Preparation sets como Done. Não registrar cargas extras para esses sinais.
- Abrir + Superset e escolher o segundo exercício pelo nome. A interface deve
  mostrar o nome do parceiro, sem letras de grupos.
- Registrar Walking por 13 minutos, velocidade 4,5 km/h e inclinação de 13%.
- Recarregar e retomar: sinais, grupo e cardio devem permanecer.
- Desconectar o navegador, enviar e confirmar que nada chegou à API.
- Reconectar, aguardar sincronização e recarregar o histórico.
- Conferir sinais true/false/null, grupos e cardio na API e pelo helper SQLite. Exatamente uma
  sessão nova, sem duplicação. Guardar screenshots e e2e-recording-sqlite.json.
- Para edição e migração, reutilizar tests/test_recording.py. Para exclusão de
  aquecimento dos totais e bloqueio de progressão especial, reutilizar
  tests/test_recording_analysis.py. Cronômetro e rascunho estão em
  frontend/tests/recording.test.ts.

Teste automatizado usa Chrome com viewport de celular e modelo simulado.
Não comprova funcionamento no iPhone físico nem interpretação do Ollama real.
