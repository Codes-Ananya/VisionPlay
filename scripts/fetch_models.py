"""Fetch immutable, checksum-verified MediaPipe assets from Google's distribution bucket."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

BASE = "https://storage.googleapis.com/mediapipe-models"
MODELS = {
    "pose": ("pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
             "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"),
    "hand": ("hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
             "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"),
}
folder = Path(__file__).resolve().parents[1] / "models"
folder.mkdir(exist_ok=True)
for name, (remote, expected) in MODELS.items():
    path = folder / f"{name}.task"
    if path.is_file() and sha256(path.read_bytes()).hexdigest() == expected:
        print(path)
        continue
    with urlopen(f"{BASE}/{remote}", timeout=45) as response:
        data = response.read(20 * 1024 * 1024)
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected checksum for {remote}")
    temporary = path.with_suffix(".part")
    temporary.write_bytes(data)
    temporary.replace(path)
    print(path)
