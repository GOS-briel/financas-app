# "Parar Finanças": PRIMEIRO desliga o Tailscale Serve, depois encerra só os
# processos do app.
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\parar_financas.ps1
param([switch]$Pausa)

. (Join-Path $PSScriptRoot 'financas_comum.ps1')

$codigo = 0

try {
    if (Desligar-Serve) { Registrar-Linha 'Serve desligado: nada publicado.' }
    else { Registrar-Linha 'ATENÇÃO: o Serve continua ligado.'; $codigo = 1 }
} catch {
    Registrar-Linha ('ATENÇÃO: falha ao desligar o Serve: {0}' -f $_.Exception.Message)
    $codigo = 1
}

try {
    foreach ($servico in $Servicos) {
        $processos = Obter-ProcessosDoApp $servico.Script
        foreach ($processo in $processos) {
            # O pythonw do venv abre um segundo processo: um pode sair junto com o outro
            Stop-Process -Id $processo.ProcessId -Force -ErrorAction SilentlyContinue
        }
        for ($i = 0; $i -lt 20 -and (Obter-ProcessosDoApp $servico.Script).Count -gt 0; $i++) {
            Start-Sleep -Milliseconds 500
        }
        if ((Obter-ProcessosDoApp $servico.Script).Count -gt 0) {
            Registrar-Linha ('ATENÇÃO: {0} não encerrou.' -f $servico.Nome); $codigo = 1
        } elseif ($processos.Count -gt 0) {
            Registrar-Linha ('Parado: {0}.' -f $servico.Nome)
        } else {
            Registrar-Linha ('Já estava parado: {0}.' -f $servico.Nome)
        }
        if ((Obter-DonosDaPorta $servico.Porta).Count -gt 0) {
            Registrar-Linha ('A porta {0} segue ocupada por outro programa (não é do app; não mexi).' -f $servico.Porta)
        }
    }
} catch {
    Registrar-Linha ('ERRO ao parar: {0}' -f $_.Exception.Message)
    $codigo = 1
}

Encerrar $codigo -Pausa:$Pausa
