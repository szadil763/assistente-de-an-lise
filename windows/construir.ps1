# Monta a pasta "build\bundle": Python embutido + dependências + app.
# Roda no GitHub Actions (windows-latest) antes de compilar o instalador.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$raiz = Split-Path -Parent $PSScriptRoot
$build = Join-Path $raiz "build"
$bundle = Join-Path $build "bundle"
$pyVer = "3.12.8"

if (Test-Path $build) { Remove-Item $build -Recurse -Force }
New-Item -ItemType Directory -Force "$bundle\python", "$bundle\app" | Out-Null

function Checar($etapa) { if ($LASTEXITCODE -ne 0) { throw "Falhou: $etapa (código $LASTEXITCODE)" } }

Write-Host "==> Baixando Python $pyVer embutido"
$zip = Join-Path $build "python-embed.zip"
Invoke-WebRequest "https://www.python.org/ftp/python/$pyVer/python-$pyVer-embed-amd64.zip" -OutFile $zip
Expand-Archive $zip "$bundle\python"

# O Python embutido ignora site-packages por padrão; este arquivo liga isso.
$pth = Get-ChildItem "$bundle\python\python*._pth" | Select-Object -First 1
@("python312.zip", ".", "Lib\site-packages", "..\app", "import site") |
    Set-Content $pth.FullName -Encoding ASCII

$py = "$bundle\python\python.exe"

Write-Host "==> Instalando pip e dependências"
Invoke-WebRequest "https://bootstrap.pypa.io/get-pip.py" -OutFile "$build\get-pip.py"
& $py "$build\get-pip.py" --no-warn-script-location
Checar "get-pip"
& $py -m pip install --no-warn-script-location -r "$raiz\requirements.txt"
Checar "pip install"

Write-Host "==> Copiando o app"
Copy-Item "$raiz\app.py", "$raiz\VERSION" "$bundle\app\"
Copy-Item "$raiz\requirements.txt", "$raiz\requirements-gpu.txt" "$bundle\app\"
Copy-Item "$raiz\core" "$bundle\app\core" -Recurse
Copy-Item "$raiz\static" "$bundle\app\static" -Recurse
Copy-Item "$raiz\modelos" "$bundle\app\modelos" -Recurse
Copy-Item "$raiz\.streamlit" "$bundle\app\.streamlit" -Recurse
Get-ChildItem "$bundle\app" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

Copy-Item "$raiz\windows\iniciar.bat" "$bundle\iniciar.bat"
Copy-Item "$raiz\windows\iniciar-celular.bat" "$bundle\iniciar-celular.bat"
Copy-Item "$raiz\windows\instalar-ollama.ps1" "$bundle\instalar-ollama.ps1"

Write-Host "==> Tesseract (OCR) com português"
choco install tesseract -y --no-progress
$tess = "C:\Program Files\Tesseract-OCR"
if (-not (Test-Path "$tess\tesseract.exe")) { throw "Tesseract não foi instalado em $tess" }
Copy-Item $tess "$bundle\tesseract" -Recurse
Invoke-WebRequest "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/por.traineddata" -OutFile "$bundle\tesseract\tessdata\por.traineddata"
if ((Get-Item "$bundle\tesseract\tessdata\por.traineddata").Length -lt 500000) { throw "por.traineddata inválido" }
$env:TESSDATA_PREFIX = "$bundle\tesseract\tessdata"
$langs = (& "$bundle\tesseract\tesseract.exe" --list-langs) -join " "
Write-Host $langs
if (($langs -notmatch "\bpor\b") -or ($langs -notmatch "\bosd\b")) { throw "Faltam idiomas no Tesseract (precisa por e osd)" }

Write-Host "==> Gerando o ícone"
& $py "$raiz\windows\gerar_icone.py" "$bundle\icone.ico"
Checar "icone"

$mb = [math]::Round((Get-ChildItem $bundle -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "==> Pronto: $mb MB em $bundle"
