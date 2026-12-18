# Baixa e instala o Ollama em modo silencioso. Nunca derruba a instalação do app:
# se falhar, o próprio app orienta a instalar o Ollama depois.
$ProgressPreference = "SilentlyContinue"
try {
    $destino = Join-Path $env:TEMP "OllamaSetup.exe"
    Invoke-WebRequest "https://ollama.com/download/OllamaSetup.exe" -OutFile $destino -UseBasicParsing
    Start-Process $destino -ArgumentList "/SILENT" -Wait
    Remove-Item $destino -Force -ErrorAction SilentlyContinue
} catch {
    Write-Host "Não consegui instalar o Ollama agora: $_"
}
exit 0
