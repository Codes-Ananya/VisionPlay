$log = Join-Path $env:LOCALAPPDATA 'VisionPlay\visionplay.log'
Get-Content -LiteralPath $log -Tail 100
