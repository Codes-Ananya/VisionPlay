# VisionPlay

VisionPlay is a webcam-controlled motion arcade for Windows. Play on a monitor or TV, create a local profile, and use your body to play. Camera processing and session storage run locally.

![VisionPlay game library featuring Pulse Rush](docs/screenshots/game-library.png)

## Play on Windows

Install **64-bit Python 3.12**, connect a webcam, and open PowerShell in the repository folder. Run the installer once, then launch the arcade.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install_windows.ps1
.\scripts\run_windows.bat
```

The installer sets up Python dependencies and downloads the MediaPipe models. The game can run offline after setup. It opens fullscreen by default. Add `--windowed` to launch in a window or `--camera 1` to select a specific webcam. Press **Esc** to exit.

Use the mouse or **Tab** and **Enter** to navigate. When hand tracking is active, point at a control, briefly hold a pinch, then release to select it.

## Games

| Game | How to play | Players |
| --- | --- | --- |
| **Balloon Pop** | Reach to pop drifting balloons. | Solo or simultaneous two-player |
| **Goalkeeper** | Deflect the ball with any tracked body part. Save bubbles show where you made contact. | Solo or alternating turns |
| **Dune Dash** | Raise your hand to jump and lower it to crouch. Your starting hand height sets the middle line. After a loss, Play Again fills over three seconds and starts the next run. | Solo |
| **Pulse Rush** | Reach for coins, dodge obstacles, and complete exercises to the beat. | Solo with a full-body webcam view |

## Pulse Rush

Pulse Rush combines a neon arena, a live skeleton overlay, an original soundtrack, and a fitness dashboard. The game adjusts the cue pattern based on recent performance.

![Pulse Rush gameplay with a neon arena, tracked skeleton, coins, and the live fitness HUD](docs/screenshots/pulse-rush-gameplay.png)

1. Clear the space around you and step back until your head, hands, and shoes fit in the camera view.
2. Select **Pulse Rush**, then **Play solo**. Choose a one-, two-, or three-minute session and adjust or mute the audio. **Heel raises** are the default low-impact mode. Select **Jumps** if you prefer.
3. Raise one hand to join. Stand comfortably still while the game calibrates, then follow the countdown.
4. Reach left or right for coins, raise your hands for rewards, duck under beams, and jump or rise onto your toes as floor hazards arrive. Exercise prompts cover arm bends, both-arm extensions, squats, and knee raises.
5. Hold both hands overhead to pause. From the pause menu you can resume or finish the session.

### Fitness dashboard and history

The live HUD shows active time, repetitions, successful dodges, intensity, and combo. A repetition counts after the movement returns to rest. Active time and intensity reflect observed motion and are separate from the game score. Pauses and tracking interruptions suspend gameplay and active-time accumulation.

![Pulse Rush results with score, repetitions, accuracy, and the intensity timeline](docs/screenshots/pulse-rush-results.png)

Select **History** from the lobby or results to compare sessions and see your personal best. History belongs to the active local profile. **Clear history** asks for confirmation before removing that profile’s Pulse Rush sessions and best score.

![Pulse Rush session history](docs/screenshots/pulse-rush-history.png)

The screenshots above show simulated tracking data. They contain no webcam footage.

## Develop and test

With the Windows environment set up, run the automated suite and console replay.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check visionplay tests
.\.venv\Scripts\python.exe -m visionplay.main --replay tests/fixtures/full_console.json
```

To try the camera-free simulation, run `.\scripts\run_windows.bat --synthetic --windowed`. Pulse Rush itself uses full-body camera input. Its automated tests use synthetic landmark sequences to check individual movements, tracking loss, scoring, and session history.

- [Windows deployment and packaging](docs/DEPLOYMENT.md)
- [Gestures and calibration](docs/GESTURES.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Third-party dependencies and attribution](docs/THIRD_PARTY.md)
