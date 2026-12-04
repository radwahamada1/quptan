# One-time setup: creates a private Python environment for Quptan and installs what she needs.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -r requirements.txt
Write-Host "Done. Start Quptan with:  .\.venv\Scripts\pythonw.exe run_quptan.pyw" -ForegroundColor Green
