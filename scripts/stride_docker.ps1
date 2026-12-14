[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('build', 'start', 'stop', 'status', 'logs', 'backup', 'import', 'restore')]
    [string]$Action,
    [string]$Source,
    [string]$EnvFile,
    [string]$ProjectName = 'stride',
    [switch]$ConfirmDataChange
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $EnvFile) { $EnvFile = Join-Path $projectRoot '.docker.env' }
$compose = @('--project-name', $ProjectName, '--env-file', $EnvFile, '-f',
    (Join-Path $projectRoot 'compose.yaml'), '-f', (Join-Path $projectRoot 'compose.production.yaml'))
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'

function Invoke-StrideCompose {
    param([Parameter(Mandatory)] [string[]]$ComposeArguments)
    & docker compose @compose @ComposeArguments
    if ($LASTEXITCODE -ne 0) { throw "Docker falhou ao executar: $($ComposeArguments -join ' ')" }
}

function Require-EnvironmentFile {
    if (-not (Test-Path -LiteralPath $EnvFile)) {
        throw "Crie $EnvFile a partir de .docker.env.example antes de usar a instalação principal."
    }
}

function Get-StrideContainer {
    $container = ((& docker compose @compose ps -aq stride) | Select-Object -Last 1).Trim()
    if (-not $container) { throw 'O contêiner do Stride não está criado.' }
    return $container
}

function Get-RunningStrideContainer {
    $container = ((& docker compose @compose ps -q stride) | Select-Object -Last 1).Trim()
    if (-not $container) { throw 'O contêiner do Stride não está em execução.' }
    return $container
}

function New-BackupPath {
    param([string]$Prefix)
    $directory = Join-Path $projectRoot 'backups'
    New-Item -ItemType Directory -Force $directory | Out-Null
    return Join-Path $directory ("{0}-{1}.db" -f $Prefix, (Get-Date -Format 'yyyyMMdd-HHmmss'))
}

function Copy-HostDatabase {
    param([string]$Database, [string]$Destination)
    if (-not (Test-Path -LiteralPath $python)) { throw "Python do projeto não encontrado: $python" }
    & $python (Join-Path $PSScriptRoot 'sqlite_backup.py') $Database $Destination
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível criar a cópia SQLite.' }
}

function Backup-ContainerDatabase {
    Get-RunningStrideContainer | Out-Null
    $target = New-BackupPath 'stride'
    $snapshot = @'
import sqlite3

with sqlite3.connect('/data/fitness.db') as source, sqlite3.connect('/tmp/stride-backup.db') as destination:
    source.backup(destination)
    assert destination.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
'@
    $snapshot | & docker compose @compose exec -T stride python -
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível criar a cópia interna do banco.' }
    $encoded = "import base64; print(base64.b64encode(open('/tmp/stride-backup.db', 'rb').read()).decode())" |
        & docker compose @compose exec -T stride python -
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível ler a cópia interna do banco.' }
    [IO.File]::WriteAllBytes($target, [Convert]::FromBase64String(($encoded -join '')))
    "from pathlib import Path; Path('/tmp/stride-backup.db').unlink()" |
        & docker compose @compose exec -T stride python -
    if ($LASTEXITCODE -ne 0) { throw 'O backup foi criado, mas o arquivo temporário não foi removido.' }
    return $target
}

function Import-IntoVolume {
    param([string]$Database)
    if (-not (Test-Path -LiteralPath $Database)) { throw "Banco não encontrado: $Database" }
    Invoke-StrideCompose -ComposeArguments @('down')
    Invoke-StrideCompose -ComposeArguments @('create', 'stride')
    $container = Get-StrideContainer
    & docker cp $Database "${container}:/data/fitness.db"
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível copiar o banco para o volume Docker.' }
    "import os; os.chmod('/data/fitness.db', 0o666)" |
        & docker compose @compose run --rm --no-deps --user root -T --entrypoint python stride -
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível ajustar a permissão do banco importado.' }
    Invoke-StrideCompose -ComposeArguments @('up', '--detach')
}

switch ($Action) {
    'build' { Invoke-StrideCompose -ComposeArguments @('build') }
    'start' {
        Require-EnvironmentFile
        Invoke-StrideCompose -ComposeArguments @('up', '--detach')
        Invoke-StrideCompose -ComposeArguments @('ps')
    }
    'stop' { Require-EnvironmentFile; Invoke-StrideCompose -ComposeArguments @('down') }
    'status' { Require-EnvironmentFile; Invoke-StrideCompose -ComposeArguments @('ps') }
    'logs' { Require-EnvironmentFile; Invoke-StrideCompose -ComposeArguments @('logs', '--tail', '100') }
    'backup' { Require-EnvironmentFile; Backup-ContainerDatabase }
    'import' {
        Require-EnvironmentFile
        if (-not $ConfirmDataChange) { throw 'Use -ConfirmDataChange para importar dados pessoais ao Docker.' }
        if (-not $Source) { $Source = Join-Path $projectRoot 'fitness.db' }
        $sourceBackup = New-BackupPath 'before-docker-import'
        Copy-HostDatabase $Source $sourceBackup
        Import-IntoVolume $Source
        "Banco importado. Backup do banco anterior: $sourceBackup"
    }
    'restore' {
        Require-EnvironmentFile
        if (-not $ConfirmDataChange) { throw 'Use -ConfirmDataChange para restaurar um backup no Docker.' }
        if (-not $Source) { throw 'Informe -Source com o caminho do backup que deve ser restaurado.' }
        $currentBackup = Backup-ContainerDatabase
        Import-IntoVolume $Source
        "Banco restaurado. Backup do estado anterior: $currentBackup"
    }
}
