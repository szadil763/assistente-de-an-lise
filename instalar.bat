@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo === Instalacao do Assistente de Sessao ===
echo.

REM --- 1. Python ---
where py >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado. Tentando instalar o Python 3.12 pelo winget...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo.
  echo Se a instalacao terminou, FECHE esta janela e rode o instalar.bat de novo.
  echo Se deu erro, instale o Python 3.12 em python.org ^(marque "Add python.exe to PATH"^).
  pause
  exit /b 1
)

REM --- 2. Ambiente e dependencias ---
if not exist .venv (
  py -3 -m venv .venv
  if errorlevel 1 (
    echo Nao consegui criar o ambiente. Confira a versao do Python ^(use 3.11 ou 3.12^).
    pause
    exit /b 1
  )
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo Falha ao instalar. Veja a mensagem acima.
  pause
  exit /b 1
)

set /p GPU=Este computador tem placa de video NVIDIA? (S/N):
if /i "%GPU%"=="S" pip install -r requirements-gpu.txt

REM --- 3. Ollama (modelo de linguagem local) ---
where ollama >nul 2>nul
if errorlevel 1 (
  echo.
  echo Ollama nao encontrado. Tentando instalar pelo winget...
  winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
  echo Se nao funcionou, instale manualmente em ollama.com e abra o programa.
)

echo.
set /p MODELO=Baixar agora o modelo de linguagem qwen2.5:7b? (S/N):
if /i "%MODELO%"=="S" (
  ollama pull qwen2.5:7b
  if errorlevel 1 echo Nao deu para baixar agora. Abra o Ollama e rode:  ollama pull qwen2.5:7b
)

REM --- 4. Atalho na area de trabalho ---
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Assistente de Sessao.lnk'); $s.TargetPath='%~dp0iniciar.bat'; $s.WorkingDirectory='%~dp0'; $s.Save()"
if not errorlevel 1 echo Atalho "Assistente de Sessao" criado na area de trabalho.

echo.
echo Pronto. Para abrir o app, use o atalho "Assistente de Sessao" ou o iniciar.bat.
echo Na primeira transcricao o app baixa o modelo de voz da internet ^(so uma vez^).
echo.
pause
