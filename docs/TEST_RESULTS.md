# Test results

Environment used for local verification was Linux x86-64, Python 3.12.14, three visible CPUs, and no webcam device.

| Check | Status | Evidence |
| --- | --- | --- |
| Pytest | PASS | 15 passed, 0 failed |
| Ruff and pip check | PASS | Static checks and installed package compatibility |
| Dependency audit | PASS | No known vulnerabilities reported in the final virtual environment. The first scan identified pip and pytest advisories, resolved by upgrading to pip 26.2 and pytest 9.0.3. |
| Scripted console session | PASS | Guest entry, left-hand pop, pause, resume, result persistence, carousel, two-player Reaction Targets, winner, return home |
| Headless startup | PASS | Synthetic and missing-camera desktop paths |
| Prerecorded pose inference | PASS | 24 of 24 frames yielded a pose. Mean frame processing was 52.6 ms on this Linux environment. Fixture was a repeated upstream MediaPipe pose image encoded as MJPEG at 12 FPS. |
| Hand inference smoke | PASS | One hand detected in the upstream MediaPipe thumb-up test photo |
| Prerecorded pose/hand association | NOT VERIFIED | No hands were associated on the pose clip. Synthetic association test covers two people. |
| Python wheel | PASS | Built `visionplay-0.1.0-py3-none-any.whl` locally |
| Windows dependency availability | PASS | Downloaded Windows x64 wheels for the three top-level runtime pins |
| Windows installer, executable, and startup | BLOCKED | Linux environment. Repeatable scripts and CI are included. |
| Physical camera, TV, and two-player tracking | NOT VERIFIED | No target PC, webcam, or TV exposed to this session. |

Use the SDL dummy drivers for headless testing. The replay image is a diagnostic snapshot, and the replay's fixed 20 Hz clock is independent of measured rendering performance.
