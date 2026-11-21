$ErrorActionPreference = 'Stop'
$launcher = Join-Path $PSScriptRoot 'run_windows.bat'
$startup = [Environment]::GetFolderPath('Startup')
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $startup 'VisionPlay.lnk'))
$link.TargetPath = $env:ComSpec
$link.Arguments = '/c ""' + $launcher + '""'
$link.WorkingDirectory = Split-Path -Parent $PSScriptRoot
$link.WindowStyle = 7
$link.Save()
