# Funções comuns do "Iniciar Finanças" e do "Parar Finanças" (12.8b).
# Só caminhos relativos a esta pasta: o repositório é público.

$ErrorActionPreference = 'Stop'

$Raiz = Split-Path -Parent $PSScriptRoot
$PastaLogs = Join-Path $Raiz 'logs'
$Pythonw = Join-Path $Raiz 'venv\Scripts\pythonw.exe'

$Servicos = @(
    @{ Nome = 'API'; Porta = 5000; Script = (Join-Path $Raiz 'backend\servir.py'); Extra = '' },
    @{ Nome = 'Frontend'; Porta = 5500; Script = (Join-Path $Raiz 'scripts\servidor_frontend.py')
       Extra = ('--log "{0}"' -f (Join-Path $PastaLogs 'frontend.log')) }
)

# As duas regras do Tailscale Serve (privado; nunca Funnel)
$Regras = [ordered]@{ '/' = 'http://127.0.0.1:5500'; '/api' = 'http://127.0.0.1:5000' }

function Registrar-Linha([string]$Texto) {
    New-Item -ItemType Directory -Force $PastaLogs | Out-Null
    $arquivo = Join-Path $PastaLogs 'iniciar-parar.log'
    if ((Test-Path $arquivo) -and (Get-Item $arquivo).Length -gt 200KB) {
        Move-Item -Force $arquivo "$arquivo.1"
    }
    Add-Content -Path $arquivo -Encoding utf8 -Value ('{0} {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Texto)
    Write-Host $Texto
}

function Obter-Tailscale {
    $comando = Get-Command tailscale.exe -ErrorAction SilentlyContinue
    if ($comando) { return $comando.Source }
    $padrao = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
    if (Test-Path $padrao) { return $padrao }
    throw 'Tailscale não encontrado.'
}

function Executar-Tailscale([string[]]$Argumentos) {
    # No PowerShell 5.1, o stderr de um .exe viraria erro fatal com 'Stop'
    $ErrorActionPreference = 'Continue'
    $ts = Obter-Tailscale
    $saida = (& $ts @Argumentos 2>&1 | Out-String)
    return @{ Codigo = $LASTEXITCODE; Saida = $saida }
}

# Estado do Serve: caminho -> destino, e se há algo publicado na internet
function Obter-Serve {
    $ErrorActionPreference = 'Continue'
    $ts = Obter-Tailscale
    $texto = (& $ts serve status --json | Out-String)
    if ($LASTEXITCODE -ne 0) { throw 'Não foi possível ler o tailscale serve status.' }
    $estado = @{ Caminhos = @{}; Funnel = $false }
    $json = $texto | ConvertFrom-Json
    if ($json.Web) {
        foreach ($site in $json.Web.PSObject.Properties) {
            foreach ($caminho in $site.Value.Handlers.PSObject.Properties) {
                $estado.Caminhos[$caminho.Name] = $caminho.Value.Proxy
            }
        }
    }
    if ($json.AllowFunnel) {
        foreach ($item in $json.AllowFunnel.PSObject.Properties) {
            if ($item.Value) { $estado.Funnel = $true }
        }
    }
    return $estado
}

# Desliga a configuração inteira do Serve e confere. Devolve $true se nada ficou publicado.
function Desligar-Serve {
    Executar-Tailscale @('serve', '--https=443', 'off') | Out-Null
    return ((Obter-Serve).Caminhos.Count -eq 0)
}

# Só os processos do app: Python rodando o script DESTE projeto, pelo caminho completo
function Obter-ProcessosDoApp([string]$Script) {
    @(Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" | Where-Object {
            $_.CommandLine -and $_.CommandLine.IndexOf($Script, [StringComparison]::OrdinalIgnoreCase) -ge 0
        })
}

function Obter-DonosDaPorta([int]$Porta) {
    @(Get-NetTCPConnection -State Listen -LocalPort $Porta -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique)
}

function Encerrar([int]$Codigo, [switch]$Pausa) {
    if ($Pausa) { Read-Host 'Pressione Enter para fechar' | Out-Null }
    exit $Codigo
}
