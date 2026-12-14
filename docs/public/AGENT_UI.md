# Agent: explicação de manutenção e organização da revisão

A aba Agent apresenta um resumo da última avaliação, a quantidade de propostas
pendentes e acesso à explicação de manter ou aguardar. Decisão de manter a
estrutura do plano não significa que nenhuma meta específica mudou.

`review_presentation.maintenance_notes` usa o snapshot salvo da análise, sem
chamar o modelo. A projeção de leitura de `list_analyses` também atende análises
antigas, sem reescrever seus dados nem atribuir novas justificativas ao Qwen.
As notas têm origem `program_recorded_facts`, datas e convenção de carga.

Quando há duas exposições comparáveis, reps na faixa mas abaixo do teto e RIR
no alvo, o texto explica por que não há suporte para subir carga ainda. A carga
registrada é referência, não uma meta recém-aprovada. Aumento de reps com a mesma
carga pode continuar sendo uma proposta separada.

RIR ausente ou observações incompatíveis produzem uma explicação de insuficiência,
não uma garantia de manutenção adequada. RIR zero continua conhecido. Uma proposta
específica de alteração de carga não recebe uma nota contraditória de manutenção.

## Organização

- Resumo recente, sem repetir o histórico inteiro de execuções.
- Explicações por exercício em `Why keep or wait?`.
- Propostas pendentes em cartões recolhíveis, com antes/depois e ações após abrir.
- Cálculos e limitações completos em `Why this suggestion?`.
- Decisões anteriores, erros e logs preservados em seções recolhíveis.
- Conversa preservada em `Ask JHONY`.
- Propostas pendentes de semanas antigas continuam acessíveis fora do histórico.

Não há remoção de análises, propostas, referências ou registros reais.

## Verificação desta entrega

- Quatro testes novos de manutenção, nove de análise, cinco de apresentação,
  oito de justificativa e dezenove de FastAPI aprovados.
- Setenta testes frontend, TypeScript e build aprovados.
- Instância isolada `run-6w5oiqem`, respostas de modelo controladas, sem Ollama.
- Explicação inspecionada em viewport móvel e desktop. Rejeição feita pelo
  navegador e confirmada no SQLite descartável, sem alteração dos treinos.
- Capturas em `.verification-runs/run-6w5oiqem/evidence/`.

Não houve teste no iPhone físico nem nova avaliação de julgamento do modelo.
A implementação apresenta fundamentos verificáveis para a decisão; não descobre
uma motivação interna do modelo nem comprova eficácia do treino.
