"""VisionPlay executable entry point and deterministic replay runner."""
import argparse
import json
import logging
import os
import sqlite3
from pathlib import Path
from time import monotonic

import pygame as pg

from .camera import Camera
from .console import Console
from .simulation import Script, person
from .storage import Store
from .tracking import Snapshot, Tracker
from .ui import H, W, View


def arguments():
    parser = argparse.ArgumentParser(description="VisionPlay motion arcade")
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--synthetic", action="store_true")
    inputs.add_argument("--video", type=Path)
    inputs.add_argument("--camera", type=int)
    inputs.add_argument("--replay", type=Path)
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--models", type=Path, default=Path(
        os.environ.get("VISIONPLAY_MODELS", Path.cwd() / "models")))
    parser.add_argument("--data", type=Path, default=Path(
        os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "VisionPlay")
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--max-seconds", type=float, help="Stop after this many seconds")
    return parser.parse_args()


def replay(path, screenshot):
    data = json.loads(path.read_text(encoding="utf-8"))
    tracker = Tracker(smoothing=1)
    source = Script(data["frames"])
    console = Console(Store(":memory:"), data.get("seed", 7), data.get("round_seconds"))
    dt = 1 / data.get("fps", 30)
    for tick in range(round(data["seconds"] / dt) + 1):
        now = tick * dt
        console.update(tracker.update(now, source.read(now)), dt)
    assert console.events == data["transitions"], (console.events, data["transitions"])
    for expected in data.get("scores", []):
        assert console.store.best(expected["game"]) == [
            tuple(row) for row in expected["leaderboard"]
        ]
    print(json.dumps({"scene": console.scene, "transitions": console.events}))
    if screenshot:
        pg.image.save(View().draw(console, None, "Replay", 1 / dt, True), screenshot)
    console.store.db.close()


def desktop_event(console, event, viewport, focus):
    if event.type == pg.MOUSEWHEEL and console.scene == "playground":
        console.scroll = max(0, min(29, console.scroll - event.y))
        return focus
    if event.type in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN):
        if event.type == pg.MOUSEBUTTONDOWN and event.button != 1:
            return focus
        x, y = event.pos
        hit = None
        if viewport.collidepoint(x, y):
            hit = console.hit(((x - viewport.x) / viewport.width,
                               (y - viewport.y) / viewport.height))
        if hit and event.type == pg.MOUSEBUTTONDOWN:
            console.context.navigation.reset()
            console.dispatch(hit)
        return hit
    if event.type != pg.KEYDOWN:
        return focus
    if console.scene == "game" and event.key == pg.K_p:
        console.go("pause")
        return None
    if console.scene == "keyboard":
        char = event.unicode.upper()
        if len(char) == 1 and char in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
            console.dispatch("char:" + char)
            return focus
        if event.key == pg.K_BACKSPACE:
            console.dispatch("erase")
            return focus
    controls = [control.key for control in console.controls()]
    if not controls:
        return None
    if event.key in (pg.K_LEFT, pg.K_RIGHT) and console.scene in {"home", "playground"}:
        console.context.navigation.reset()
        console.dispatch("prev" if event.key == pg.K_LEFT else "next")
    elif event.key in (pg.K_TAB, pg.K_UP, pg.K_DOWN, pg.K_LEFT, pg.K_RIGHT):
        reverse = event.key in (pg.K_UP, pg.K_LEFT) or (
            event.key == pg.K_TAB and event.mod & pg.KMOD_SHIFT)
        index = controls.index(focus) if focus in controls else (0 if reverse else -1)
        return controls[(index + (-1 if reverse else 1)) % len(controls)]
    elif event.key in (pg.K_RETURN, pg.K_KP_ENTER):
        console.context.navigation.reset()
        default = "save_name" if console.scene == "keyboard" else controls[0]
        console.dispatch(focus if focus in controls else default)
    return focus


def main():
    args = arguments()
    pg.init()
    if args.replay:
        try:
            replay(args.replay, args.screenshot)
        finally:
            pg.quit()
        return
    args.data.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=args.data / "visionplay.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    storage_warning = ""
    try:
        store = Store(":memory:" if args.synthetic else args.data / "visionplay.sqlite")
    except sqlite3.Error:
        logging.exception("Opening local database failed")
        store = Store(":memory:")
        storage_warning = "Temporary storage"
    console = Console(store)
    clock = pg.time.Clock()
    screen = pg.display.set_mode((960, 540) if args.windowed else (0, 0),
                                 pg.RESIZABLE if args.windowed else pg.FULLSCREEN)
    pg.display.set_caption("VisionPlay")
    pg.mouse.set_visible(True)
    view = View()
    tracker = Tracker(smoothing=1 if args.synthetic else .65)
    desktop_tracker = Tracker(smoothing=1)
    desktop_play = False
    focus = None
    started = monotonic()
    camera = None
    camera_settings = None
    last_stamp = None
    adaptive_quality = None
    slow_since = None
    preference = None
    snap = None
    duo = False
    running = True
    scaled = None
    try:
        while running and console.scene != "quit":
            runner_active = console.scene == "game" and console.game.key == "runner"
            pulse_active = console.scene == "game" and console.game.key == "pulse"
            dt = min(clock.tick(60 if runner_active or pulse_active else 30) / 1000, .12)
            now = monotonic()
            if args.max_seconds is not None and now - started >= args.max_seconds:
                break
            width, height = screen.get_size()
            scale = min(width / W, height / H)
            target = max(1, round(W * scale)), max(1, round(H * scale))
            ox, oy = (width - target[0]) // 2, (height - target[1]) // 2
            viewport = pg.Rect((ox, oy), target)
            join_desktop = False
            for event in pg.event.get():
                if event.type == pg.QUIT or (event.type == pg.KEYDOWN and event.key == pg.K_ESCAPE):
                    running = False
                    break
                if args.synthetic:
                    if event.type == pg.KEYDOWN and event.key == pg.K_2:
                        duo = not duo
                else:
                    scene = console.scene
                    if (scene == "lobby" and console.count == 1 and console.game.key != "pulse"
                            and event.type == pg.KEYDOWN and event.key == pg.K_SPACE):
                        join_desktop = True
                    try:
                        focus = desktop_event(console, event, viewport, focus)
                    except sqlite3.Error as exc:
                        console.message = f"Local storage error · {exc}"
                    if console.scene != scene:
                        focus = None
                        join_desktop = False
            if not running or console.scene == "quit":
                break
            if console.scene not in {"game", "pause", "results"}:
                desktop_play = False
            if join_desktop:
                desktop_play = True
            frame, status = None, "Synthetic tracking"
            if not args.synthetic:
                requested = console.quality, console.adaptive
                if requested != preference:
                    preference = requested
                    adaptive_quality, slow_since = None, None
                settings = adaptive_quality or console.quality, console.mirror
                if camera is None:
                    source = str(args.video) if args.video else (
                        args.camera if args.camera is not None else "auto")
                    camera = Camera(source, args.models, *settings)
                elif settings != camera_settings:
                    camera.settings = settings
                    console.context.navigation.reset()
                    console.context.gameplay.reset()
                camera_settings = settings
                runner_results = console.scene == "results" and console.round.runner is not None
                camera.runner_mode = (runner_active or runner_results) and not desktop_play
                camera.pulse_mode = pulse_active or (
                    console.scene == "lobby" and console.game.key == "pulse")
                frame = camera.latest
                status = camera.status
                if frame is not None and now - frame[0] <= .4:
                    if not desktop_play and last_stamp != frame[0]:
                        snap = tracker.update(frame[0], frame[2], smooth_hands=not runner_active)
                        last_stamp = frame[0]
                    latency = round(max(0, monotonic() - frame[0]) * 1000)
                    mode = settings[0]
                    if camera.runner_mode or camera.pulse_mode:
                        capture_fps = getattr(camera, "capture_fps", None)
                        mode = f"Cam {capture_fps:.0f} fps" if capture_fps else "Fast input"
                    status += f" · {latency} ms · {mode}"
                    if console.adaptive and settings[0] != "Low" and frame[3] > .075:
                        slow_since = now if slow_since is None else slow_since
                        if now - slow_since > 5 and console.scene != "game":
                            adaptive_quality = "Balanced" if settings[0] == "High" else "Low"
                            slow_since = None
                    else:
                        slow_since = None
                elif not desktop_play:
                    snap = tracker.update(now, ())
                    slow_since = None
            if args.synthetic or desktop_play:
                mx, my = pg.mouse.get_pos()
                x = max(0, min(1, (mx - ox) / target[0]))
                y = max(0, min(1, (my - oy) / target[1]))
                keys = pg.key.get_pressed()
                head_x = x if desktop_play else .34 + .25 * x
                move_body = console.scene == "game" and console.game.key == "goal"
                body_x = head_x if move_body else .34
                raising = args.synthetic and console.scene == "lobby" and keys[pg.K_SPACE]
                hand = (.34, .20) if raising else (x, y)
                if runner_active:
                    hand = (x, .57)
                    if console.round.runner.hand_guide is not None:
                        hand = (x, .76 if keys[pg.K_DOWN] else .42 if keys[pg.K_SPACE] else .57)
                people = [person(body_x, .64, hand, pg.mouse.get_pressed()[0],
                                 head=(head_x, .44))]
                if args.synthetic and keys[pg.K_p]:
                    people[0] = person(.34, .64, (.39, .20), second=(.28, .20))
                if duo:
                    people.append(person(.75, .64, (.76, .20) if keys[pg.K_SPACE]
                                         else (1 - x, y)))
                if args.synthetic and keys[pg.K_l]:
                    people = []
                input_tracker = tracker if args.synthetic else desktop_tracker
                snap = input_tracker.update(now, people)
                if desktop_play:
                    last_stamp = None
                if join_desktop:
                    console.start_round([snap.players[0].ident])
                elif desktop_play and console.scene != "game":
                    snap = Snapshot(now)
            if storage_warning:
                status += f" · {storage_warning}"
            scene = console.scene
            console.update(snap, dt)
            if console.scene != scene:
                focus = None
            if console.scene == "quit":
                break
            canvas = view.draw(console, frame, status, clock.get_fps(), args.synthetic,
                               focus, desktop_play)
            screen.fill((0, 0, 0))
            if target == (W, H):
                screen.blit(canvas, (ox, oy))
            else:
                if scaled is None or scaled.get_size() != target:
                    scaled = pg.Surface(target, 0, canvas)
                pg.transform.scale(canvas, target, scaled)
                screen.blit(scaled, (ox, oy))
            pg.display.flip()
        if args.screenshot:
            pg.image.save(view.canvas, args.screenshot)
    finally:
        if camera:
            camera.close()
        store.db.close()
        pg.quit()


if __name__ == "__main__":
    main()
