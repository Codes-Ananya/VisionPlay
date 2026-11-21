$shortcut = Join-Path ([Environment]::GetFolderPath('Startup')) 'VisionPlay.lnk'
if (Test-Path -LiteralPath $shortcut) { Remove-Item -LiteralPath $shortcut }
