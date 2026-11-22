# VisionPlay

VisionPlay is a Python motion arcade for a television and USB webcam. It processes camera frames locally and uses the same tracking pipeline for menus and games. Play as Guest or create a local nickname.

![Game library after a scripted session](docs/console.png)

## Start on Windows

Install Python 3.12 (64-bit). From the repository folder in PowerShell, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_windows.ps1
scripts\run_windows.bat
```

The installer downloads dependencies and checksummed MediaPipe model files. Gameplay is offline. VisionPlay opens fullscreen and searches camera indexes 0–3. Press Escape for administrative recovery. Select a specific camera using `scripts\run_windows.bat --camera 1`.

In live mode, click menu controls or use Tab and Enter. Left and Right browse games, and the mouse wheel scrolls the playground. Type a nickname directly and press Enter to save. In a solo lobby, press Space to join with the mouse and keyboard. Move the mouse to reach in Balloon Pop and Goalkeeper. In Dune Dash, press Space to jump and hold Down to crouch. Press P to pause. Raise a hand in the lobby to join with camera tracking. Two-player rounds use camera tracking.

## Run without a webcam

```sh
python -m venv .venv
# Activate this environment using the command for your shell.
python -m pip install pygame-ce==2.5.6
python -m visionplay.main --synthetic --windowed
python -m visionplay.main --replay tests/fixtures/full_console.json
```

In interactive simulation, move the mouse to point or reach and hold the left button briefly to pinch. Hold Space to join, press Space to jump in Dune Dash, and hold Down to crouch. Hold P to pause, press 2 to toggle a second player, and hold L to simulate tracking loss. Replay uses timestamped observations and validates scene transitions and persisted scores.

## Games

| Game | Motion | Modes |
| --- | --- | --- |
| Balloon Pop | Reach to pop drifting balloons | Solo or simultaneous competition |
| Goalkeeper | Deflect footballs with any tracked body part | Solo or alternating turns |
| Dune Dash | Your first hand position after the countdown sets the middle line. Raise your hand to jump or lower it to crouch. | Solo |

## More information

- [TV and Windows deployment](docs/DEPLOYMENT.md)
- [Gestures and calibration](docs/GESTURES.md)
- [Architecture and game development](docs/ARCHITECTURE.md)
- [Test results and validation limits](docs/TEST_RESULTS.md)
- [Project status and continuation](PROJECT_STATUS.md)
- [Third-party dependencies and model attribution](docs/THIRD_PARTY.md)
