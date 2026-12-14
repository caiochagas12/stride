# Equipamento e variações

O nome curto é apresentação. O campo `equipment` distingue `cable`, `dumbbell`,
`machine`, `barbell`, `bodyweight` e `unknown`. Máquina inclui modelos com anilhas
ou torre; `load_convention` continua registrando como os quilogramas foram anotados.
Não há identificação automática do modelo físico da máquina.

## Interface

No editor da ficha, toque no equipamento recolhido abaixo do exercício. Escolha
Equipment e, se necessário, Load recorded. Trocar o equipamento cria uma nova
identidade na ficha e remove nextTargets, loadReference e loadStepKg anteriores.
As sessões passadas não mudam. Para um exercício personalizado, Equipment aparece
no formulário de inclusão. A lista Progress só acrescenta o equipamento ao nome
quando é necessário distinguir séries com o mesmo nome curto.

## Persistência e comparação

A migração SQLite adiciona uma coluna opcional equipment, sem alterar nomes,
quilogramas, repetições, RIR ou datas antigos. Rodar a migração novamente é seguro.
Novos registros passam pela validação Python e pelo contrato HTTP gerado.
O campo acompanha o formulário, o cache offline, o envio, a consulta e o reload.

As referências e condições numéricas exigem a mesma variante e a mesma convenção.
Equipamento explicitamente unknown não habilita referência nem comparação numérica.
Registros legados sem campo preservam compatibilidade; inferência de leitura usa
somente nomes/convenções explícitos. Nome genérico não comprova o aparelho.
Análises antigas preservam seu snapshot; o novo guia vale para novas chamadas.
Mesmo equipamento e convenção não comprovam a mesma máquina, ajuste ou técnica.

## Conhecimento local do JHONY

`fitness_agent/equipment.py` mantém o guia usado na seleção, revisão e conversa.
O contexto de revisão inclui equipment_facts, calculados sem reescrever o snapshot.
Isso fornece instruções e fatos a cada consulta; não retreina nem modifica o Qwen.
Não há acesso à internet durante a análise. Carga é calculada pelo Python, nunca
convertida entre equipamentos a partir de uma frase ou número livre do modelo.
Mudanças continuam exigindo aprovação. O modelo ainda pode errar sua explicação.

Referências do guia:

- https://pubmed.ncbi.nlm.nih.gov/37535335/ : máquinas e pesos livres nas condições
  estudadas; não oferece uma conversão de quilogramas.
- https://pmc.ncbi.nlm.nih.gov/articles/PMC12277279/ : elevação lateral em cabo e
  halter, 24 participantes e oito semanas; não generalizar a toda remada.

## Verificação reproduzível

Execute a suíte do projeto e o gerador de contrato conforme AGENTS.md. A receita
`.agents/skills/verify-fitness-agent/features/equipment.md` descreve o fluxo real.
A avaliação opcional `tests/evaluate_equipment.py --output <arquivo>` usa Ollama
local e quatro casos fictícios, sem ler o banco pessoal. Mantém a mesma rubrica e
registra até uma correção por caso. Não equivale a uma revisão completa de treino.

Nesta implementação: a última rodada do Qwen passou 3/4 cenários, com cinco chamadas
incluindo a correção. O caso same_variant marcou corretamente compare, mas preencheu
transferred_load_kg com 30 e depois 3, quando o esperado era null. Reprovado e preservado.
Os controles determinísticos de separação, persistência e limpeza de metas passaram.
Não foi demonstrada compreensão perfeita do modelo nem comportamento no iPhone físico.
