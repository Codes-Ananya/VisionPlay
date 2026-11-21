import sys

import pygame as pg

from visionplay import main


def test_desktop_round_with_camera_still_opening(monkeypatch, tmp_path):
    class OpeningCamera:
        latest = None
        status = "Opening camera"

        def __init__(self, *args):
            pass

        def close(self):
            pass

    def key(value):
        return pg.event.Event(pg.KEYDOWN, key=value, mod=0, unicode="")

    scenes = []
    original_draw = main.View.draw

    def draw(view, console, *args):
        scenes.append(console.scene)
        return original_draw(view, console, *args)

    inputs = iter([
        [key(pg.K_RETURN)],
        [pg.event.Event(pg.MOUSEBUTTONDOWN, button=1, pos=(350, 405))],
        [key(pg.K_SPACE)],
        [key(pg.K_p)],
        [key(pg.K_RETURN)],
        [key(pg.K_ESCAPE)],
    ])
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    monkeypatch.setattr(main, "Camera", OpeningCamera)
    monkeypatch.setattr(main.View, "draw", draw)
    monkeypatch.setattr(pg.event, "get", lambda: next(inputs))
    monkeypatch.setattr(sys, "argv", ["visionplay", "--windowed", "--camera", "0",
                                     "--data", str(tmp_path)])
    main.main()

    assert scenes == ["home", "lobby", "game", "pause", "game"]
