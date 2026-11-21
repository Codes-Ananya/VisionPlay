$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
py -3.12 -m venv .venv
if ($LASTEXITCODE) { throw 'Install Python 3.12 from python.org and retry.' }
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements.txt
if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
& $python -m pip check
if ($LASTEXITCODE) { throw 'Dependency validation failed.' }
& $python scripts/fetch_models.py
if ($LASTEXITCODE) { throw 'Model setup failed.' }
