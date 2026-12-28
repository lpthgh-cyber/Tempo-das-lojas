@echo off
REM Tempo das Lojas v2 - abre a interface web em modo aplicativo do Chrome
REM Sem barra de endereco, parecendo programa instalado.
REM Pre-requisito: o servidor ja estar rodando (interface_web.py) OU
REM este script inicia o servidor minimizado antes de abrir.
setlocal
set PORTA=8765
set URL=http://127.0.0.1:%PORTA%/
REM Tenta localizar o Chrome nos caminhos padrao
set CHROME=
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe
if not defined CHROME if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" set CHROME=%LocalAppData%\Google\Chrome\Application\chrome.exe
REM Inicia o servidor em segundo plano (se a porta ja estiver em uso, ele encerra e o existente continua)
start "Tempo das Lojas - servidor web" /min python "%~dp0interface_web.py" --porta %PORTA% --sem-navegador
timeout /t 2 /nobreak >nul
if defined CHROME (
  start "" "%CHROME%" --app=%URL%
) else (
  start "" %URL%
)
endlocal
