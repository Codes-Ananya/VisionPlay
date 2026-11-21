param([int]$Camera = 0)
& (Join-Path $PSScriptRoot 'run_windows.bat') --windowed --camera $Camera
