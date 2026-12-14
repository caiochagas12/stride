# Equipamentos e variações

Use control.py start, build atual e SQLite descartável, worker desligado.
Não usar registros pessoais. Referência: docs/public/EQUIPMENT.md.

1. Criar ficha fictícia com Row, equipment=machine, convenção de anilhas por lado
   e nextTargets. Abrir editor e expandir o equipamento.
2. Escolher Cable. Confirmar nome curto e remoção da meta antiga. Salvar pela
   interface e verificar equipment=cable na API.
3. Iniciar ficha, preencher duas séries fictícias e enviar. Conferir equipment,
   convenção e valores no SQLite. Recarregar: somente uma sessão deve existir.
4. Exercitar load_reference/progressão com o mesmo nome e 30 kg em cabo, halter e
   máquina: não compartilhar referência ou comparação. Unknown explícito não
   autoriza ajuste numérico. Reaproveitar test_equipment.py e test_change_support.py.
5. Capturar tela estreita e ampla. Encerrar control.py stop, mantendo evidências.

Modelo real é separado: tests/evaluate_equipment.py. Informar acertos, falhas,
correções e limites; não ocultar reprovações nem chamar fixture de treino real.
