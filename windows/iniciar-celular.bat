@echo off
chcp 65001 >nul
title Assistente de Sessao (acesso pelo celular) - feche esta janela para encerrar
cd /d "%~dp0app"
set PYTHONUTF8=1
set STREAMLIT_BROWSER_GATHER_USAGE_STATS=false
echo Abrindo o Assistente de Sessao no navegador...
echo (Deixe esta janela aberta enquanto usa o app. Feche-a para encerrar.)
echo.
"%~dp0python\python.exe" -m core.iniciar --rede
if errorlevel 1 (
  echo.
  echo O app fechou com erro. Tire uma foto desta tela e envie para quem deu o programa.
  pause
)
