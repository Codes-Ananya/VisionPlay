$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = '.\.venv\Scripts\python.exe'
& $python scripts/fetch_models.py
if ($LASTEXITCODE) { throw 'Model setup failed.' }
& $python -m pip install pyinstaller==6.17.0
if ($LASTEXITCODE) { throw 'PyInstaller installation failed.' }
& $python -m PyInstaller --noconfirm --onedir --windowed --name VisionPlay `
    --paths . --collect-all mediapipe --add-data 'models:models' `
    --add-data 'visionplay/assets:visionplay/assets' scripts/packaged_entry.py
if ($LASTEXITCODE) { throw 'Packaging failed.' }
foreach ($file in @('VisionPlay.exe', '_internal\models\pose.task', '_internal\models\hand.task',
                    '_internal\visionplay\assets\pulse-rush.wav')) {
    if (-not (Test-Path (Join-Path 'dist\VisionPlay' $file))) { throw "Missing package file $file" }
}
