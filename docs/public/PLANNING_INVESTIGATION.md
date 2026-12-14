# Investigação de volume e descanso

## Diagnóstico

Há restrições da política do programa e limitações de execução do modelo.
Nenhuma regra de produção foi alterada nesta investigação.

| Contrafactual no PPL-UL fictício | Validador |
| --- | --- |
| Estagnação no meio da faixa: 3 para 4 séries | Bloqueado |
| Duas execuções no topo da faixa: 3 para 4 séries | Permitido |
| Duas execuções abaixo da faixa e RIR baixo: 3 para 2 séries | Permitido |
| Queda entre séries, descanso planejado 120 s, incremento conhecido: 150 s | Bloqueado, a redução de carga tomou prioridade no catálogo |
| Mesmos dados, incremento desconhecido: 120 para 150 s | Permitido |
| Queda entre séries, incremento desconhecido, descanso já em 180 s: 210 s | Bloqueado pelo teto do catálogo |

O validador de volume verifica apenas duas exposições, topo ou abaixo da faixa.
Não existe condição específica para quatro semanas estagnadas no meio da faixa.
No descanso, o catálogo escolhe uma opção numérica antes da revisão: redução de
carga pode impedir que o ajuste de descanso seja oferecido como alternativa.
O teto operacional do catálogo é 180 s, embora o schema de transporte aceite
valores maiores. Isso é política do software, não demonstração de dose ideal.

## Modelo: capacidade sob orientação não é proatividade

Três sondagens com a orientação de considerar a alternativa retornaram maintain.
Isso sozinho não prova incapacidade: escolher manter pode ser uma decisão válida.
Em seguida, duas sondagens pediram explicitamente representar as alterações
permitidas, sem escolher outra intervenção preferida e sem aplicar nada.

- Redução de séries: o modelo emitiu sets=2, mas não citou plan.volume. Repetiu a
  omissão após o feedback e foi bloqueado. A alteração, com os IDs de evidência
  corretos, tinha sido aceita pelo validador no controle offline.
- Descanso: emitiu restSeconds=150, mas não citou session.effort. Após feedback,
  retirou a proposta e respondeu maintain. A proposta pedida não foi entregue.

Foram cinco execuções com modelo e sete chamadas, incluindo correções. Nenhuma
proposta dirigida foi entregue completa. Não contar essas sondagens como testes
aprovados de volume/descanso nem como demonstração de eficácia. As seis verificações
offline confirmaram as permissões/bloqueios esperados. Todos os bancos ficaram
inalterados durante a avaliação e foram removidos ao terminar.

A primeira expectativa offline de descanso estava errada: pedia 210 s sobre uma
prescrição já em 180 s. O diagnóstico identificou o teto existente. A execução
parcial original foi preservada em planning-gates-offline-20261027; a segunda
explicitou a prescrição de 120 s e manteve um caso separado para testar o teto.

## Próxima implementação recomendada

1. Calcular o padrão observado em múltiplas exposições, distinguindo estabilidade,
   queda, progresso, comparação inválida e meta aprovada ainda não executada.
2. Representar alternativas elegíveis separadamente, com condições e evidências
   vinculadas pelo Python. O modelo escolhe ou recusa alternativas; não reconstrói
   IDs de evidência para uma alteração que já é conhecida pelo programa.
3. Registrar hipótese, mudança proposta, métricas observáveis e critério de
   reavaliação antes de pedir aprovação. A possibilidade de resultado inconclusivo
   faz parte do contrato.
4. Avaliar alterações de volume/descanso com observações posteriores. O padrão
   estagnado não implica automaticamente aumentar séries ou descanso.

Essa recomendação muda a estrutura da decisão, não afrouxa a fiscalização para
aceitar uma resposta incompleta. O uso de IDs de alternativas deve ser avaliado
separadamente do julgamento do modelo, para não atribuir ao Qwen evidências
adicionadas pelo Python. Nenhuma nova política de treino foi adotada aqui.

## Reproduzir

```powershell
.\.venv\Scripts\python.exe tests/investigate_planning.py --output outputs/gates-new
.\.venv\Scripts\python.exe tests/investigate_planning.py --model qwen3:4b --output outputs/gates-model-new
.\.venv\Scripts\python.exe tests/investigate_planning.py --model qwen3:4b --directed --probes decline_fewer_sets decline_rest_unknown_increment --output outputs/gates-directed-new
```

Use pastas de saída novas. O script cria apenas bancos temporários com fixtures
sintéticas; não usa fitness.db. Relatórios preservam condições, rejeições, pedidos
e respostas. Não houve mudança na aplicação, no modelo ativo ou nos dados pessoais.
A suíte completa não foi repetida por uma investigação sem alteração de produção.
