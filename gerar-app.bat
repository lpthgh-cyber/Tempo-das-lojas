@echo off
REM Gera o executavel "Tempo das Lojas.exe" neste PC (uma vez).
REM O icone ja vai embutido no .exe — depois e so abrir o .exe.
cd /d %~dp0
python construir_exe.py
pause
