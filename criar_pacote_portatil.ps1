$ErroActionPreference = "Stop"

$raizProjeto = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $raizProjeto

$pastaDestino = Join-Path $raizProjeto "DIAGNOSTICO_HARDWARE"
$pastaDist = Join-Path $raizProjeto "dist"
$executavel = Join-Path $pastaDist "DiagnosticoHardware.exe"

if (-not (Test-Path $executavel)) {
    throw "Executável não encontrado em $executavel"
}

New-Item -ItemType Directory -Path $pastaDestino -Force | Out-Null
Copy-Item -LiteralPath $executavel -Destination $pastaDestino -Force

foreach ($nome in @("config", "relatorios", "historico", "logs")) {
    New-Item -ItemType Directory -Path (Join-Path $pastaDestino $nome) -Force | Out-Null
}

$configuracoes = @{
    limite_tempo_sfc_segundos = 600
    limite_temperatura_cpu_celsius = 90
    limite_temperatura_gpu_celsius = 90
    limite_desgaste_bateria_atencao = 20
    limite_desgaste_bateria_critico = 40
    tamanho_benchmark_disco_mb = 128
}

$caminhoConfig = Join-Path $pastaDestino "config\configuracoes.json"
$configuracoes | ConvertTo-Json -Depth 3 | Set-Content -LiteralPath $caminhoConfig -Encoding UTF8

$texto = @"
Diagnostico de Hardware

Execute DiagnosticoHardware.exe diretamente desta pasta.

Os arquivos gerados serão armazenados em:
- relatorios: laudos técnicos
- historico: resultados separados por equipamento
- logs: registros de execução e erros
- config: configurações locais

Este pacote não exige Python instalado no computador utilizado.
Feche o programa antes de remover o pendrive.
"@

[System.IO.File]::WriteAllText(
    (Join-Path $pastaDestino "LEIA-ME.txt"),
    $texto,
    [System.Text.UTF8Encoding]::new($false)
)
Write-Output $pastaDestino
