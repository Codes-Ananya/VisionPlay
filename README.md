# VisionPlay

VisionPlay is a Python motion arcade for a television and USB webcam. It processes camera frames locally and uses the same tracking pipeline for menus and all five games. Play as Guest or create a local nickname.

![Game library after a scripted session](docs/console.png)

## Start on Windows

Install Python 3.12 (64-bit). From the repository folder in PowerShell, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_windows.ps1
scripts\run_windows.bat
```

The installer downloads dependencies and checksummed MediaPipe model files. Gameplay is offline. VisionPlay opens fullscreen and searches camera indexes 0–3. Press Escape for administrative recovery. Select a specific camera using `scripts\run_windows.bat --camera 1`.

In live mode, click menu controls or use Tab and Enter. Left and Right browse games, and the mouse wheel scrolls the playground. Type a nickname directly and press Enter to save. In a solo lobby, press Space to play with the mouse and keyboard while the camera starts or if it is unavailable. Move the mouse to reach or dodge, hold and release the left button to cast in Magic Hands, and use Down to duck or P to pause. Raise a hand in the lobby to join with camera tracking. Two-player rounds use camera tracking.

## Run without a webcam

```sh
python -m venv .venv
# Activate this environment using the command for your shell.
python -m pip install pygame-ce==2.5.6
python -m visionplay.main --synthetic --windowed
python -m visionplay.main --replay tests/fixtures/full_console.json
```

In interactive simulation, move the mouse to point or reach and hold the left button briefly to pinch. Hold Space to join or ready, hold P to pause, press 2 to toggle a second player, hold Down to duck, and hold L to simulate tracking loss. The second player's simulated hand mirrors mouse motion horizontally. Replay uses timestamped observations and validates scene transitions and persisted scores.

## Games

| Game | Motion | Modes |
| --- | --- | --- |
| Balloon Pop | Reach to pop drifting balloons | Solo or simultaneous competition |
| Goalkeeper | Block incoming balls using hands or torso | Solo or alternating turns |
| Dodge Challenge | Move laterally or duck | Solo |
| Magic Hands | Pinch and release to cast upward | Solo |
| Reaction Targets | Touch your own targets quickly | Solo or simultaneous competition |

## More information

- [TV and Windows deployment](docs/DEPLOYMENT.md)
- [Gestures and calibration](docs/GESTURES.md)
- [Architecture and game development](docs/ARCHITECTURE.md)
- [Test results and validation limits](docs/TEST_RESULTS.md)
- [Project status and continuation](PROJECT_STATUS.md)
- [Third-party dependencies and model attribution](docs/THIRD_PARTY.md)
