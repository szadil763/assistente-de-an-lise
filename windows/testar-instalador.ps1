# Teste de fumaça: instala em silêncio, abre o app e confere que ele responde.
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
$setup = (Get-ChildItem "$raiz\build\saida\*.exe" | Select-Object -First 1).FullName
Write-Host "Instalando $setup"

$p = Start-Process $setup -Wait -PassThru -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /MERGETASKS="!ollama,!gpu,!desktopicon"'
if ($p.ExitCode -ne 0) { throw "Instalador terminou com código $($p.ExitCode)" }

$app = Join-Path $env:LOCALAPPDATA "Programs\AssistenteDeSessao"
foreach ($f in @("iniciar.bat", "python\python.exe", "app\app.py", "icone.ico")) {
    if (-not (Test-Path (Join-Path $app $f))) { throw "Arquivo ausente após instalar: $f" }
}

Write-Host "Conferindo as bibliotecas no Python embutido"
& "$app\python\python.exe" -c "import streamlit, faster_whisper, ctranslate2, docx, requests; print('imports ok')"
if ($LASTEXITCODE -ne 0) { throw "Falha ao importar bibliotecas" }

Write-Host "Conferindo o OCR instalado"
Remove-Item Env:TESSDATA_PREFIX -ErrorAction SilentlyContinue
& "$app\python\python.exe" -c "import sys; sys.path.insert(0, r'$app\app'); from core import ocr; assert ocr.disponivel(), 'OCR indisponivel'; print('ocr ok:', ocr.localizar_tesseract())"
if ($LASTEXITCODE -ne 0) { throw "OCR não está disponível no app instalado" }

Write-Host "Conferindo que o código atualizado entra na frente do instalado"
$ov = Join-Path $env:TEMP "ov-teste"
Remove-Item $ov -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item "$app\app" $ov -Recurse
Set-Content "$ov\VERSION" "99.0.0"
$v = & "$app\python\python.exe" -c "import sys; sys.path.insert(0, sys.argv[1]); from core import versao; print(versao.versao_instalada())" $ov
if ($LASTEXITCODE -ne 0 -or $v.Trim() -ne "99.0.0") { throw "O código atualizado não ficou na frente (leu '$v')" }
Write-Host "atualização ok: $v"

Write-Host "Abrindo o app"
$env:STREAMLIT_SERVER_HEADLESS = "true"
$proc = Start-Process cmd.exe -ArgumentList "/c", "`"$app\iniciar.bat`"" -PassThru -WindowStyle Hidden
$ok = $false
for ($i = 0; $i -lt 45; $i++) {
    Start-Sleep -Seconds 2
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:8501/_stcore/health" -UseBasicParsing -TimeoutSec 3
        if ($r.Content -match "ok") { $ok = $true; break }
    } catch { }
}
if (-not $ok) { throw "O app não respondeu em 90 segundos" }
$pagina = Invoke-WebRequest "http://127.0.0.1:8501/" -UseBasicParsing
Write-Host "App respondeu (HTTP $($pagina.StatusCode))"

taskkill /PID $proc.Id /T /F | Out-Null
Get-Process python -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*AssistenteDeSessao*" } | Stop-Process -Force

Write-Host "Desinstalando"
$un = Get-ChildItem $app -Filter "unins*.exe" | Select-Object -First 1
Start-Process $un.FullName -ArgumentList "/VERYSILENT /SUPPRESSMSGBOXES" -Wait
Write-Host "TESTE OK"
