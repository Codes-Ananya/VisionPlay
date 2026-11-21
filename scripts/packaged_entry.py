import os
import sys
from pathlib import Path

from visionplay.main import main

if getattr(sys, "frozen", False):
    os.environ.setdefault("VISIONPLAY_MODELS", str(Path(sys._MEIPASS) / "models"))
main()
