@echo off
REM Tempo das Lojas v2 FUNCIONAL - servidor web com o agente
REM real dentro (app_tempo). NAO inicie o agente pela janela
REM do programa junto: um so escritor no Portal iFood.
REM Pre-requisito: Chrome do programa aberto com DRE + Portal
REM logados (botoes da propria pagina web fazem isso).
setlocal
set PORTA=8765
set URL=http://127.0.0.1:%PORTA%/
set CHROME=
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe
start "Tempo das Lojas - servidor web (agente)" /min python "%~dp0interface_web.py" --porta %PORTA% --agente --sem-navegador
timeout /t 2 /nobreak >nul
if defined CHROME (
  start "" "%CHROME%" --app=%URL%
) else (
  start "" %URL%
)
endlocal
