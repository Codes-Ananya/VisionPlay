# Windows and TV deployment

Use 64-bit Windows with a Python 3.12 installation, a USB webcam, and a 16:9 display for the intended layout. Check Windows camera privacy settings for desktop applications and close other programs using the camera. Select the TV as the primary display for fullscreen operation. The app scales its 1280 × 720 canvas to the active window or display while preserving aspect ratio.

1. From the repository root, run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_windows.ps1`.
2. Run `scripts\run_windows.bat --windowed --camera 0`. Check the mirrored preview, tracking indicator, and visible cursor. Try another index if needed.
3. Run `scripts\run_windows.bat` for fullscreen. Enter as Guest, complete calibration, and operate the playground. Play Balloon Pop with each hand, then pause and resume using gestures.
4. With two people, confirm both can join, maintain separate scores, and recover from brief loss. Try player overlap, disconnect and reconnect, and both Goalkeeper turns. Record FPS and latency from the header.
5. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/enable_autostart.ps1` to start VisionPlay after login. Use `disable_autostart.ps1` to remove the shortcut. Escape exits the app for recovery.
6. Run `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/package_windows.ps1` to build the standalone folder. Keep the contents of `dist/VisionPlay` together. Launch `VisionPlay.exe` on a clean Windows test machine before distribution. `logs_windows.ps1` shows recent application logs. The startup shortcut targets the source launcher.

The project has no confirmed minimum CPU specification. The Low preset processes 640 × 360 frames and targets 12 inference updates per second. The renderer targets 30 FPS. Higher presets require more CPU time. Windows tries DirectShow first for live cameras, with a Media Foundation fallback. The camera and backend negotiate the native capture format. Changing quality or mirror settings does not reopen the stream. Actual latency depends on the camera, drivers, and CPU.
