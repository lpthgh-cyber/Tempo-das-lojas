@echo off
REM Gera o executavel do programa neste PC (uma vez).
REM Precisa do Python instalado (com pip).
cd /d %~dp0
python -m pip install playwright pyinstaller
python -m PyInstaller --onefile --windowed --name HoraDoPastelTempo --collect-all playwright app_tempo.py
echo.
echo Pronto: dist\HoraDoPastelTempo.exe
echo Copie o config.json para junto do .exe (pasta dist).
pause
