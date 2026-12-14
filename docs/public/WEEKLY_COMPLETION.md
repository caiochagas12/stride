# Revisão ao registrar todos os treinos da semana

O gatilho automático deixou de depender de domingo às 9h. Não existe agora um
novo horário fixo de sábado: a revisão entra na fila quando as sessões salvas
cobrem o planejamento daquela semana, de segunda a domingo, em Brasília.

## Regra atual

- Com agenda preenchida, exige as ocorrências previstas por ficha. Se a mesma
  ficha aparece duas vezes na agenda, exige duas sessões dela.
- Sem agenda, exige uma sessão de cada ficha cadastrada. No cadastro pessoal
  consultado nesta alteração há Push, Pull, Legs, Upper e Lower.
- Repetir Push não substitui Lower. Origem simulada, outra semana e datas futuras
  não preenchem o que falta na semana atual.
- Enviar uma sessão ao backend é o sinal de conclusão disponível. Rascunho no
  celular ainda não enviado não conta. Isso não comprova que todas as séries
  prescritas foram realizadas nem altera as regras sobre RIR ausente.
- O servidor confere a condição a cada 60 segundos. Processamento pode aguardar
  outras análises na fila e a disponibilidade do Ollama.
- Ao reiniciar, procura a semana completa mais recente. Se não houver uma semana
  completa nem revisão anterior, não inventa uma revisão completa.
- Correções atualizam a revisão já existente, mesmo se a correção tornar a semana
  incompleta. Não duplicam a semana nem alteram decisões já aprovadas.

Manter apenas fichas que devam contar quando a agenda estiver vazia. Para
preservar outras fichas sem incluí-las no gatilho, usar a agenda explícita.
Alterar fichas não cria um histórico versionado da programação semanal; o
planejamento usado é o atual. Esse limite precisa ser tratado antes de calendários
históricos ou vários alunos.

## Onde está no código

`fitness_agent/weekly.py` contém `completed_week`. Essa função compara as
ocorrências necessárias com as sessões salvas e devolve o período elegível.

`schedule_weekly(..., when_complete=True)` usa essa condição dentro da transação
que grava a revisão, reaproveitando a persistência, invalidação e idempotência
existentes. A semana continua de segunda a domingo, mesmo que termine na sexta.

`fitness_agent/analysis.py`, em `AnalysisWorker.run`, ativa o novo modo:

```python
schedule_weekly(self.db_path, when_complete=True)
```

O caminho antigo de calendário em `due_week` foi preservado para chamadas internas
explícitas e avaliações reproduzíveis existentes. Ele não é mais o gatilho usado
pelo worker automático. Não é necessário editar o número do dia ou horário.

## Como conferir e aprender

1. Abra `fitness_agent/weekly.py` e encontre `completed_week`.
2. Leia `required`: a contagem de ocorrências exigidas vem da agenda ou das fichas.
3. Leia `weeks`: as sessões reais são agrupadas pela segunda-feira correspondente.
4. Leia `eligible`: cada ficha precisa atingir sua própria contagem, não apenas o
   total de sessões da semana.
5. Abra `fitness_agent/analysis.py` e encontre a chamada com `when_complete=True`.
6. Depois de editar Python, reinicie o servidor. F5 só recarrega a página, não o
   processo Python já iniciado. Não execute um segundo servidor na mesma porta.

Os testes usam relógio fixo e banco temporário. Não é preciso cadastrar treinos
fictícios no seu histórico para verificar a regra:

```powershell
$env:TEMP=(Resolve-Path .test-tmp).Path
$env:TMP=$env:TEMP
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_weekly_completion.py -v
```

Escolha de dia por personal continua adiada. Se ela for adicionada, será preciso
explicitar se substitui esse gatilho ou fornece uma revisão parcial em determinado
dia; são comportamentos diferentes.
