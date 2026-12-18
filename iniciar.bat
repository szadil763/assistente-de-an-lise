@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
  echo Rode primeiro o instalar.bat
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
echo Abrindo o Assistente de Sessao... (feche esta janela para encerrar)
python -m core.iniciar %*
pause
