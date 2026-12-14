# Alternativas verificadas para padrões registrados

## Comportamento

O Python procura as três exposições mais recentes do mesmo exercício na mesma ficha e origem. Não pula uma exposição incompatível. Exige convenção conhecida, mesmas cargas por série, número de séries e posição do exercício. Datas iguais não estabelecem ordem.

Com RIR conhecido e igual por série, classifica repetições totais como crescentes, decrescentes, estáveis ou mistas. RIR ausente permanece desconhecido. RIR zero é conhecido. `recorded_stagnation` significa estabilidade desses registros, não diagnóstico de platô ou sua causa.

## Alternativas

O catálogo oferece experiências limitadas, não recomendações obrigatórias.

- Estabilidade em três datas, reps dentro da faixa mas abaixo do teto, RIR no alvo e descanso planejado abaixo de 180 segundos permitem considerar mais 30 segundos, até o teto de 180.
- Duas quedas comparáveis abaixo da faixa e RIR abaixo do alvo permitem considerar uma série a menos, respeitando os validadores existentes.
- Queda de reps dentro de duas sessões comparáveis pode oferecer descanso independentemente de também existir opção de reduzir carga.
- Aumentar séries por estagnação continua bloqueado. Não há evidência individual suficiente para assumir que mais volume resolveria o problema.

Os números são política operacional conservadora do produto, não dose ideal comprovada. Sono, técnica, dor, recuperação e descanso realizado não são inferidos.

O modelo pode escolher uma alternativa ou recusar todas. Uma escolha pode vir pelo identificador ou como alteração exatamente igual à oferecida. O Python identifica essa correspondência, registra `selection_source`, vincula os fatos e passa pelos mesmos validadores. Alterações aproximadas não são convertidas em alternativas.

## Aprovação e acompanhamento

Cada nova proposta ampla preserva `monitoring` no JSON já usado pelo banco, sem migração. O objeto define observações, baseline, limitações e critérios para manter, propor reversão ou revisar. Esses critérios também entram na justificativa existente.

Para volume, observar reps e RIR das séries restantes. Remover uma série reduz o total de reps por definição; isso isoladamente não significa piora. Para descanso, uma melhora de reps em trabalho comparável é associação, não prova causal. O cronômetro não confirma quanto descanso foi realmente realizado.

A análise seguinte consulta todas as decisões aprovadas ou revertidas. `history.plan_trials` registra datas posteriores à aprovação, exclui o próprio dia e aguarda duas datas compatíveis antes de liberar outra intervenção numérica no alvo. Duas datas apenas habilitam revisão dos registros. Não disparam aprovação, reversão nem diagnóstico automático. Convenção, carga, ordem ou RIR incompatíveis mantêm o resultado inconclusivo.

## Verificação reproduzível

```powershell
$env:TEMP=(Resolve-Path .test-tmp).Path
$env:TMP=$env:TEMP
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_intervention_options.py -v
.\.venv\Scripts\python.exe tests\evaluate_intervention_options.py --output outputs\options-new-run
```

A avaliação usa quatro verificações dirigidas com Ollama local e bancos descartáveis. Confere três escolhas específicas e uma recusa. Não mede escolha espontânea nem eficácia fisiológica. Os testes de persistência confirmam que só a aprovação muda a ficha e que desfazer restaura o estado anterior, preservando sessões.

## Evidências de 28/10/2026

- `outputs/intervention-options-20261028/report.json` preserva a primeira bateria, com uma aprovação em quatro e sete chamadas. O modelo misturou seleção por ID com alterações livres.
- A segunda tentativa foi interrompida por um erro no avaliador ao acessar uma seleção vazia. O avaliador passou a tratar esse caso como reprovação.
- A terceira tentativa mostrou que o modelo devolvia a alteração correta, mas recusava representar a escolha pelo ID. O sistema passou a reconhecer correspondências exatas, sem afrouxar os valores nem conceder crédito por citar evidências.
- `outputs/intervention-options-v4-20261028/report.json` tem quatro aprovações em quatro chamadas. As três escolhas vieram por alteração exata do catálogo, não pelo ID.
- `outputs/agent-quality-options-20261028/report.json` tem nove aprovações em doze chamadas, com seis respostas iniciais e três corrigidas. A rubrica existente foi preservada.
- A suíte completa passou com 392 testes. O teste adicional de aprovação e reversão foi executado no módulo focado. Os relatórios do modelo confirmam bancos inalterados e limpeza dos diretórios temporários.

## Limites

Não houve teste com resultados humanos posteriores nem comprovação de volume ideal. A revisão automática ainda depende dos dados registrados e pode recusar uma conclusão. O catálogo desta entrega cobre os experimentos de volume e descanso descritos acima. Aumentar volume, trocar exercícios ou divisão exige os demais fundamentos já fiscalizados pelo projeto.
