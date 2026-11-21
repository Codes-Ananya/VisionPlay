# VisionPlay implementation status

## Current milestone

Local development candidate spanning all three phases. The repository contains a working synthetic console, live and recorded vision adapters, and five playable game implementations. Physical acceptance and Windows release checks remain open.

- Phase 1 includes shared tracking, context-separated gestures, a navigation playground, calibration, and recorded and synthetic sources.
- Phase 2 includes a fullscreen library, Guest and named profiles, Balloon Pop, settings, SQLite scores, and a leaderboard.
- Phase 3 adds Goalkeeper, Dodge Challenge, Magic Hands, Reaction Targets, and competitive Balloon Pop, Reaction Targets, and alternating Goalkeeper.
- The public release license needs an explicit owner decision. GitHub authentication supplied to this environment was invalid. No repository was created or pushed.

## Local Windows baseline

- The extracted source has no Git history. The existing Python 3.12.10 virtual environment and both MediaPipe models were reused. The pinned development requirements were installed into that environment.
- All 15 tests passed, the deterministic console replay returned home with its expected transitions and scores, and pip reported no broken requirements. Ruff passed with `.python-runtime` excluded because that directory contains the standalone Python distribution.
- Windows identified a Lenovo FHD Webcam. The Balanced camera adapter processed its first live frame from index 0 after 59.3 seconds in one smoke test. The standard Windows launcher opened a responsive window with `--windowed --camera 0`. No camera frames were saved. Gesture reliability, reconnect, calibration, TV scaling, and physical multiplayer still need hands-on validation. Packaging and autostart were not tested in this session.

## Windows controls and performance follow-up

- Live menus support mouse and keyboard, and pressing Space in a solo lobby starts a mouse-controlled round through the shared tracker. A regression test covers entering, joining, pausing, and resuming with the camera still opening. All 16 tests, Ruff with the local runtime excluded, and the deterministic replay passed.
- The Lenovo at index 0 delivered its first inferred Balanced frame in 2.42 seconds, compared with 59.3 seconds in the earlier smoke test. The updated adapter delivered 15.7 snapshots per second across 40 frames, with median processing time of 47 ms excluding capture wait. Changing quality and mirror kept the stream open.
- In a headless rendering microbenchmark with representative frame sizes, mean draw time changed from 3.56 to 2.12 ms on Welcome and from 2.20 to 0.67 ms in the library. Fullscreen TV performance and hands-on gesture behavior still need validation.

## Preview and interface follow-up

- Live and prerecorded frames preserve the source aspect ratio and full view with padding where needed. Preview and tracking use the same fitted image. The library shows an unobstructed preview, calibration uses a brighter feed, and the redesigned header separates camera status, input, and performance.
- All 17 tests, Ruff with the local runtime excluded, and the deterministic replay passed. A local Low-preset webcam smoke test delivered the first inferred frame in 2.41 seconds and averaged 12.1 tracking updates per second across 24 frames. No webcam frames were saved. Framing and gesture comfort on the TV still need hands-on validation.

## Navigation pinch follow-up

- Navigation uses the raw fingertip gap relative to palm size. It holds the original target through small cursor movements, confirms release across fresh frames, and retains the active hand until tracking loses it. Gameplay gesture interpretation remains separate.
- Tests cover near and far hand sizes, an extra hand appearing, momentary release jitter, duplicate frames, drift near button edges, cancellation over a neighboring control, and tracking loss. All 21 tests, Ruff with the local runtime excluded, and the deterministic replay passed. Pinch comfort and false activations still need live testing on the TV.

## Guided auto-calibration

- The Calibration menu offers guided automatic capture of the center, upper-left, and lower-right pointing positions from the shared tracking snapshots. The live preview marks the fingertip and captured positions. The user reviews the range before saving it for the active profile. Manual setup is also available.
- All 23 tests, Ruff with the local runtime excluded, and the deterministic replay passed. Regression coverage checks repeated frames, tracking loss, insufficient reach, and saving only on confirmation. The guide and review screens were checked with synthetic frames. A hands-on webcam run is still needed to validate the instructions and hold behavior at TV distance.

## Open implementation and validation work

- Test live pinch reliability, camera reconnect, sustained FPS, calibration, and display behavior on the target TV and Windows PC.
- Record a consented motion fixture with two people, both hands visible, overlaps, occlusions, entry, and reentry. Test actual hand ownership and false activations through the complete recorded pipeline. Keep personal recordings outside Git.
- The tracker uses proximity-based IDs and can swap players during crossings or assign new IDs after sustained occlusion. The visible pause and restart controls provide recovery. Improve continuity if measured overlap tests require it.
- Calibration guides framing and gesture practice and records pointing bounds. It does not yet gate every step on successful gesture recognition. Cursor mapping is absolute.
- Camera selection uses a command-line device index. Windows live capture prefers DirectShow with Media Foundation as a fallback. Quality and mirror changes reuse the open stream. Quality controls processing resolution and target update rate. Native capture resolution depends on the device and backend.
- Game registration centralizes metadata, but game-specific behavior still shares the round and renderer modules. The playground carousel updates immediately without a swipe animation.
- Execute the Windows packaging and autostart scripts. Verify bundled model licensing and redistribution terms before shipping an executable.
- Select an open-source license and authorize publication. Follow `docs/PUBLISHING.md` and verify the existing repository and authenticated account.

## Resume

From the repository root, install pins into a Python 3.12 virtual environment and run:

```sh
python -m pip install -r requirements.txt -r requirements-dev.txt
python scripts/fetch_models.py
python -m ruff check .
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m pytest -q
SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python -m visionplay.main --replay tests/fixtures/full_console.json
```

Then follow the camera and multiplayer acceptance sequence in `docs/DEPLOYMENT.md`. Current measured results are in `docs/TEST_RESULTS.md`.
