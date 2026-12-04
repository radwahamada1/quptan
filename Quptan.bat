@echo off
rem Start Quptan without a console window.
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "run_quptan.pyw"
