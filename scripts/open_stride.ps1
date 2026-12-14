[CmdletBinding()]
param(
    [switch]$CheckOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$project = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $project '.docker.env'
$site = 'http://127.0.0.1:8766/app'
$health = 'http://127.0.0.1:8766/api/health'
$tailscaleCli = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
$tailscaleApp = Join-Path $env:ProgramFiles 'Tailscale\tailscale-ipn.exe'

function Test-StrideEndpoint {
    param([string]$Url)
    try { return (Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 }
    catch { return $false }
}

function Test-DockerReady {
    & docker version --format '{{.Server.Version}}' 2>$null | Out-Null
    return $LASTEXITCODE -eq 0
}

function Wait-Until {
    param([scriptblock]$Condition, [int]$Seconds, [string]$Failure)
    $deadline = (Get-Date).AddSeconds($Seconds)
    while (-not (& $Condition)) {
        if ((Get-Date) -ge $deadline) { throw $Failure }
        Start-Sleep -Seconds 2
    }
}

function Start-DockerDesktop {
    if (Test-DockerReady) { return }
    Write-Host 'Iniciando o Docker. Isso pode levar até dois minutos na primeira abertura.' -ForegroundColor Yellow
    & docker desktop start
    if ($LASTEXITCODE -ne 0) { throw 'O Docker Desktop não iniciou.' }
    Wait-Until -Condition ${function:Test-DockerReady} -Seconds 120 -Failure 'O Docker não ficou pronto em dois minutos.'
}

function Start-Stride {
    Start-DockerDesktop
    Write-Host 'Conferindo e sincronizando a configuração do Stride...' -ForegroundColor Yellow
    & (Join-Path $PSScriptRoot 'stride_docker.ps1') -Action start
    if ($LASTEXITCODE -ne 0) { throw 'O Stride não iniciou com a configuração esperada.' }
    Wait-Until -Condition { Test-StrideEndpoint $health } -Seconds 60 -Failure 'O Stride não respondeu após iniciar.'
}

function Get-PrivateHost {
    if (-not (Test-Path -LiteralPath $envFile)) { throw 'O arquivo .docker.env não foi encontrado.' }
    $line = Get-Content -LiteralPath $envFile | Where-Object { $_ -match '^FITNESS_PRIVATE_HOST=' } | Select-Object -First 1
    if (-not $line) { throw 'FITNESS_PRIVATE_HOST não foi definido em .docker.env.' }
    $privateHostValue = $line.Split('=', 2)[1].Trim()
    if (-not $privateHostValue) { throw 'FITNESS_PRIVATE_HOST está vazio em .docker.env.' }
    return $privateHostValue
}

function Get-TailscaleStatus {
    if (-not (Test-Path -LiteralPath $tailscaleCli)) { throw 'Tailscale não foi encontrado neste computador.' }
    $raw = & $tailscaleCli status --json
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível consultar o Tailscale.' }
    return $raw | ConvertFrom-Json
}

function Start-Tailscale {
    $status = Get-TailscaleStatus
    if ($status.BackendState -eq 'Running') { return $status }
    if (-not (Test-Path -LiteralPath $tailscaleApp)) { throw 'O aplicativo do Tailscale não foi encontrado.' }
    Write-Host 'Iniciando o Tailscale...' -ForegroundColor Yellow
    Start-Process -FilePath $tailscaleApp -WindowStyle Hidden
    Wait-Until -Condition { (Get-TailscaleStatus).BackendState -eq 'Running' } -Seconds 30 -Failure 'O Tailscale não ficou pronto. Abra o Tailscale e confirme a conexão.'
    return Get-TailscaleStatus
}

function Ensure-PrivateProxy {
    param([string]$PrivateHost)
    $raw = & $tailscaleCli serve status --json
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível consultar o acesso privado do Tailscale.' }
    $serve = $raw | ConvertFrom-Json
    $endpoint = $serve.Web.PSObject.Properties["${PrivateHost}:443"]
    $handler = if ($endpoint) { $endpoint.Value.Handlers.PSObject.Properties['/'] } else { $null }
    if ($handler -and $handler.Value.Proxy -eq 'http://127.0.0.1:8766') { return }
    Write-Host 'Configurando o acesso privado do iPhone...' -ForegroundColor Yellow
    & $tailscaleCli serve --bg --https=443 http://127.0.0.1:8766
    if ($LASTEXITCODE -ne 0) { throw 'O acesso privado do iPhone não pôde ser configurado.' }
}

try {
    Start-Stride
    $privateHost = Get-PrivateHost
    Start-Tailscale | Out-Null
    Ensure-PrivateProxy $privateHost
    $phoneUrl = "https://${privateHost}/app"
    if (-not (Test-StrideEndpoint $phoneUrl)) { throw "O Stride abriu neste PC, mas o iPhone não foi confirmado em $phoneUrl." }
    Write-Host ''
    Write-Host 'Stride pronto.' -ForegroundColor Green
    Write-Host "Computador: $site"
    Write-Host "iPhone:     $phoneUrl"
    if (-not $CheckOnly) { Start-Process $site }
} catch {
    Write-Host ''
    Write-Host "Stride não está pronto: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
