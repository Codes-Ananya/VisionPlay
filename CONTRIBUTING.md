# Contributing

Use a Python 3.12 virtual environment and install `requirements.txt` and `requirements-dev.txt`. Run `python -m ruff check .`, `python -m pytest -q`, and `python -m visionplay.main --replay tests/fixtures/full_console.json`. Use SDL dummy video and audio drivers for headless execution. Add a deterministic regression for changes to gestures, tracking, or game scoring. Document whether evidence came from synthetic input, prerecorded video, or physical hardware. Leave recordings, profile databases, model binaries, and credentials outside Git.
