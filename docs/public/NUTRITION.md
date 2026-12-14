# Acompanhamento nutricional auditável

## Usar no Stride

1. Abra **Nutrition** e **+ Registrar peso ou cintura**.
2. Escolha Peso ou Cintura, a data e o valor. O formulário tem somente esses três campos.
   Peso usa kg; cintura usa cm, explicitamente na altura do umbigo. Não há conversão de unidades.
3. Salve. O formulário fecha e mostra uma confirmação; em erro, mantém os valores.
4. Se o dia já possui medida, o diálogo mostra o valor vigente e pede aprovação.
   Cancelar não modifica o banco; confirmar mantém as versões anteriores.

Os blocos de perfil e de limites não aparecem nesta tela. Os dados do perfil já
salvos continuam disponíveis ao backend; as validações e os limites do relatório
permanecem internos. O frontend não informa condições de medição não preenchidas.

Perguntas como “como está meu peso corporal?” ou “resuma minha alimentação” usam
o mesmo agente atual. A resposta nutricional é formatada pelo Python com fatos,
hipóteses e limites. Não depende de o Ollama estar disponível nem aceita números
substituídos pela geração do modelo. Não foi criado outro agente.

## Regras dos dados

As janelas são sete dias de calendário terminando na data de referência e os sete
dias imediatamente anteriores. Cada dia tem no máximo um valor ativo de peso.
Quatro pesagens em cada janela permitem comparar médias. `minimum` em `report`
permite configurar o critério em código. A média disponível continua visível com
menos dados, acompanhada da cobertura e da recusa de concluir tendência.

O relatório padrão é móvel, com sete dias, não necessariamente segunda a domingo.
Uma semana explícita pedida ao agente usa segunda a domingo. Datas nutricionais
usam America/Recife, UTC−03, independentemente do fuso configurado no Windows.
Datas futuras são recusadas nos formulários e na API.

A cintura usa a medição mais recente como referência e compara com a mais recente
de uma semana ISO anterior no mesmo local anatômico. Mais de uma medição na mesma
semana não vira uma comparação entre semanas. O nome do ponto é explícito, como
`umbigo`, sem inferir o ponto de registros antigos. “Outro” sozinho é ambíguo.

Peso estável e cintura menor produzem apenas uma hipótese de composição corporal.
Não há cálculo de gordura perdida. Quatro janelas com cobertura e médias com
amplitude menor que 0,2 kg apenas sugerem revisar dados e rotina. Esse critério
operacional não é diagnóstico de platô. Nenhum valor de calorias é solicitado pela interface nem alterado automaticamente.

Limites operacionais dos novos registros são 20–400 kg e 30–250 cm. Diferenças
maiores que 5 kg ou 8 cm em até dois dias pedem confirmação. Valores não finitos
e negativos são recusados. A verificação alimentar usa 4/4/9 kcal por grama e pede
confirmação quando a diferença supera o maior entre 100 kcal e 20% do total.
Essas verificações identificam possíveis erros de entrada; não validam saúde ou
precisão de uma dieta. Dados históricos fora desses limites não são apagados.

## Cálculos e limites

Mifflin–St Jeor simplificada estima gasto em repouso. A interface não oferece
fator de atividade, TDEE ou meta calórica. Sem os campos da equação e um peso
informado, REE fica indisponível. Referência sem data pode sustentar a estimativa
de repouso, mas não uma tendência; `ree_input` identifica o peso e sua origem.

A fórmula foi conferida no [artigo original indexado no PubMed](https://pubmed.ncbi.nlm.nih.gov/2305711/).
O [NIDDK](https://www.niddk.nih.gov/health-information/weight-management/body-weight-planner)
também distingue planejamento energético e atividade. O DOI ADA fornecido na
especificação retornou HTTP 403 nesta conferência; não foi usado para criar
limiares clínicos. A consistência do ponto da fita segue a regra do produto.

## Arquivos e armazenamento

- `fitness_agent/nutrition.py` valida registros, calcula janelas e gera o relatório.
- `fitness_agent/measurements.py` continua servindo os gráficos existentes e
  registra revisões do endpoint antigo quando o diário está disponível.
- `fitness_agent/api.py` oferece `/api/nutrition`, `/api/nutrition/profile`,
  `/api/nutrition/entries` e `/api/nutrition/export`, com a proteção local existente.
- `fitness_agent/agent.py` encaminha perguntas nutricionais suportadas ao relatório
  determinístico. Não promete entender toda formulação em linguagem natural.
- `frontend/src/components/nutrition/NutritionPage.tsx` integra os formulários e o
  resumo à página Nutrition. Os gráficos continuam em Progress. As novas mensagens estão em português; as outras telas
  mantêm o idioma anterior.

`body_measurements` não muda de esquema. Duas tabelas aditivas guardam versões do
perfil e revisões dos registros. Antes da primeira extensão de um banco existente,
uma cópia SQLite consistente é criada como `*.before-nutrition*.sqlite`.
Nenhuma referência pessoal é inserida automaticamente na inicialização.
As simulações ficam fora dos gráficos e relatórios reais. O banco pessoal recusa
origem simulada. Não há serviço externo, dependência nova ou telemetria de saúde.

## Verificar

Na raiz, execute os testes com o Python do projeto:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_nutrition.py -v
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Os testes usam bancos temporários. A receita UI/API/SQLite está em
`.agents/skills/verify-fitness-agent/features/nutrition.md`. Testes determinísticos
não medem qualidade de interpretação do Qwen. Neste fluxo, o modelo não controla
os números nem recebe autorização para prescrever alimentação.

## Revisão de escopo em 27/10/2026

Por solicitação do usuário, Nutrition é uma página separada e o site não registra ingestão calórica ou macronutrientes. O suporte de armazenamento/API anterior fica preservado por compatibilidade, sem exclusão de histórico. Os formulários de perfil e medidas fecham após a confirmação do servidor; em erro, preservam o preenchimento. A confirmação de sucesso continua sendo mostrada se uma atualização posterior do resumo falhar, evitando incentivar um segundo envio já salvo.

## Confirmação de medições

`POST /api/nutrition/measurement` devolve `saved` ou `confirmation_required`. A confirmação contém o valor vigente e um token da revisão consultada. O frontend envia `confirmed` e `expected` apenas quando o usuário confirma no diálogo. O serviço mantém a consulta e escrita dentro do lock existente. Um token antigo provoca nova confirmação, sem sobrescrever a medida mais recente. As validações numéricas continuam no Python. Não há mudança de esquema.

O agente consulta os dados locais diretamente; o link de exportação não é necessário para ele e foi removido da interface. O endpoint anterior permanece compatível, sem excluir histórico ou remover recursos internos de leitura.
