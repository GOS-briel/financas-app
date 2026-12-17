# "Iniciar Finanças": sobe a API e o frontend sem janela e SÓ ENTÃO liga o
# Tailscale Serve. Se algo falhar, o Serve fica desligado.
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\iniciar_financas.ps1
param([switch]$Pausa)

. (Join-Path $PSScriptRoot 'financas_comum.ps1')

try {
    if (-not (Test-Path $Pythonw)) { throw 'venv do projeto não encontrado.' }

    # Porta ocupada por algo que não é o app (ex.: main.py em debug, demo): recusar
    foreach ($servico in $Servicos) {
        $doApp = @(Obter-ProcessosDoApp $servico.Script | ForEach-Object { [int]$_.ProcessId })
        foreach ($dono in (Obter-DonosDaPorta $servico.Porta)) {
            if ($doApp -notcontains [int]$dono) {
                throw ('Porta {0} ocupada por outro programa (PID {1}). Feche-o e tente de novo.' -f $servico.Porta, $dono)
            }
        }
    }

    foreach ($servico in $Servicos) {
        if ((Obter-DonosDaPorta $servico.Porta).Count -eq 0) {
            $argumentos = ('"{0}" {1}' -f $servico.Script, $servico.Extra).Trim()
            Start-Process -FilePath $Pythonw -ArgumentList $argumentos -WorkingDirectory $Raiz -WindowStyle Hidden
        }
    }

    foreach ($servico in $Servicos) {
        $respondeu = $false
        for ($i = 0; $i -lt 60 -and -not $respondeu; $i++) {
            try {
                $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 -Uri ('http://127.0.0.1:{0}/' -f $servico.Porta)
                $respondeu = ($r.StatusCode -eq 200)
            } catch { Start-Sleep -Milliseconds 500 }
        }
        if (-not $respondeu) { throw ('{0} não respondeu. Veja a pasta logs.' -f $servico.Nome) }
        Registrar-Linha ('{0} no ar em 127.0.0.1:{1}' -f $servico.Nome, $servico.Porta)
    }

    # No logon o Tailscale pode demorar a conectar
    $conectado = $false
    for ($i = 0; $i -lt 60 -and -not $conectado; $i++) {
        $r = Executar-Tailscale @('status', '--json')
        $conectado = ($r.Saida -match '"BackendState":\s*"Running"')
        if (-not $conectado) { Start-Sleep -Seconds 2 }
    }
    if (-not $conectado) { throw 'O Tailscale não está conectado.' }

    foreach ($caminho in $Regras.Keys) {
        $argumentos = @('serve', '--bg')
        if ($caminho -ne '/') { $argumentos += @('--set-path', $caminho) }
        $argumentos += $Regras[$caminho]
        $r = Executar-Tailscale $argumentos
        if ($r.Codigo -ne 0) { throw ('tailscale serve falhou para {0}.' -f $caminho) }
    }

    # Conferir as DUAS regras antes de dizer que está pronto
    $serve = Obter-Serve
    foreach ($caminho in $Regras.Keys) {
        if ($serve.Caminhos[$caminho] -ne $Regras[$caminho]) { throw ('Regra {0} ausente ou errada no Serve.' -f $caminho) }
        Registrar-Linha ('Serve: {0} -> {1}' -f $caminho, $Regras[$caminho])
    }
    if ($serve.Caminhos.Count -ne $Regras.Count) { throw 'Há regras a mais no Serve.' }
    if ($serve.Funnel) { throw 'Funnel ativo: o app não pode ficar público.' }

    Registrar-Linha 'Finanças PRONTO.'
    Encerrar 0 -Pausa:$Pausa
} catch {
    Registrar-Linha ('ERRO ao iniciar: {0}' -f $_.Exception.Message)
    try {
        if (Desligar-Serve) { Registrar-Linha 'Serve desligado: nada publicado.' }
        else { Registrar-Linha 'ATENÇÃO: o Serve continua ligado. Rode "Parar Finanças".' }
    } catch { Registrar-Linha 'ATENÇÃO: não foi possível conferir o Serve.' }
    Encerrar 1 -Pausa:$Pausa
}
