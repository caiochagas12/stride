# Docker local do Stride

O Docker empacota o Stride em um ambiente isolado e repetível. A imagem contém
Python, o backend, o frontend compilado e as versões fixadas das dependências.
O banco e o Ollama ficam fora da imagem.

## O que fica onde

| Parte | Local |
|---|---|
| Código e dependências | Imagem Docker criada pelo `Dockerfile` |
| Banco ativo depois da mudança | Volume Docker `stride_data` |
| Modelo Qwen | Ollama no Windows, acessado só pelo Docker local |
| Endereço do celular | Tailscale no Windows, mantido como acesso privado |
| Backups | Pasta local `backups`, ignorada pelo Git |

O contêiner roda com um usuário sem privilégios administrativos. A porta fica
em `127.0.0.1`, então não abre o Stride para a internet. O acesso privado pelo
celular continua sendo responsabilidade do Tailscale.

`compose.yaml` é a cópia de teste. Ela usa a porta `8767`, um banco separado e
deixa a análise automática desligada por padrão. `compose.production.yaml`
completa a instalação principal. Ela usa a porta `8766`, ativa a análise e
mantém os dados no volume Docker.

## Arquivos importantes

- `Dockerfile` cria a imagem.
- `compose.yaml` inicia a cópia de teste.
- `compose.production.yaml` muda porta, banco e reinício automático para a
  instalação principal.
- `.docker.env.example` é o modelo da configuração local. Copie-o para
  `.docker.env`. Esse arquivo não entra no Git nem na imagem.
- `scripts/stride_docker.ps1` reúne os comandos de operação.
- `scripts/sqlite_backup.py` cria uma cópia consistente de SQLite, mesmo se o
  banco estiver aberto.

## O que já foi comprovado

Em 29/10/2026, em bancos descartáveis:

1. Docker Desktop 4.97.0, WSL 3.0.3, Docker 29.9.2 e Compose 5.6.1 funcionaram.
2. A imagem foi construída e a cópia de teste respondeu em `127.0.0.1:8767`.
3. Um treino fictício salvo pela interface continuou no SQLite depois de
   reiniciar o contêiner.
4. Uma análise iniciada com Ollama foi interrompida durante a execução. Depois
   do reinício, a mesma análise terminou, com uma sessão e uma análise no banco.
5. Com o Ollama indisponível, a análise ficou na fila com nova tentativa. Depois
   de restaurar o Ollama, ela terminou sem criar duplicatas.
6. A configuração principal foi testada na porta `8768` com volume Docker. A
   importação, o backup e a restauração foram feitos em banco descartável.

Em seguida, a instalação pessoal foi movida em 29/10/2026. Foram criadas duas
cópias do banco anterior antes da importação. A cópia anterior e outra extraída
do Docker passaram em `integrity_check` e tiveram as mesmas contagens nas 16
tabelas existentes. O atalho e o acesso privado pelo Tailscale também foram
confirmados.

## Preparar outra instalação principal

Estes passos servem para uma nova máquina ou para reconstruir a instalação.
Na instalação atual, o banco já está no volume Docker.

Crie a configuração local:

```powershell
Copy-Item .docker.env.example .docker.env
```

Abra `.docker.env` e preencha `FITNESS_PRIVATE_HOST` com o endereço privado já
usado pelo Tailscale. Mantenha `STRIDE_PRODUCTION_PORT=8766`.

Construa a imagem:

```powershell
.\scripts\stride_docker.ps1 -Action build
```

Antes de importar, pare qualquer servidor que já use a porta 8766. Em seguida,
importe o banco atual. O comando cria um backup local antes da importação e
pede uma confirmação explícita:

```powershell
.\scripts\stride_docker.ps1 -Action import -ConfirmDataChange
```

O arquivo `fitness.db` original continua como cópia anterior. Depois da
importação, somente o volume Docker deve receber novos registros.

## Uso diário depois da mudança

```powershell
# Iniciar depois de ligar o PC.
.\scripts\stride_docker.ps1 -Action start

# Ver se está funcionando.
.\scripts\stride_docker.ps1 -Action status

# Ler as últimas mensagens do programa.
.\scripts\stride_docker.ps1 -Action logs

# Criar um backup consistente do banco em uso.
.\scripts\stride_docker.ps1 -Action backup

# Parar o Stride preservando dados.
.\scripts\stride_docker.ps1 -Action stop
```

Para restaurar um backup, informe o arquivo e a confirmação. Antes disso, o
comando cria outra cópia do estado atual do volume:

```powershell
.\scripts\stride_docker.ps1 -Action restore `
  -Source .\backups\stride-AAAAmmdd-HHMMSS.db -ConfirmDataChange
```

## Limites atuais

O Docker não substitui Ollama nem Tailscale. Ambos ainda são programas do
Windows. O contêiner depende de Docker Desktop estar aberto e do Ollama estar
disponível para analisar treinos. Se o Ollama não estiver pronto, a análise fica
na fila e tenta novamente conforme as regras do Stride.

O banco ativo fica no volume Docker. O arquivo `fitness.db` na pasta do projeto
é a cópia anterior da mudança. Não use os dois ao mesmo tempo para registrar
treinos.
