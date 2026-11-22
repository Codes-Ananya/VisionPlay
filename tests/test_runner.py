from random import Random
from threading import Event
from types import SimpleNamespace

import pytest

from visionplay import camera
from visionplay.console import Console
from visionplay.games import GAMES, Round
from visionplay.gestures import Action, runner_hand_guide
from visionplay.runner import Obstacle, Runner
from visionplay.simulation import person
from visionplay.storage import Store
from visionplay.tracking import Tracker


def test_hand_height_guide_keeps_the_chosen_hand_and_rearms_at_chest_level():
    ready = runner_hand_guide(person(index=(.6, .46), second=(.4, .63)), None)
    assert ready.control_side == "right"
    assert ready.neutral == .50
    assert ready.command is None
    assert len(ready.hands) == 2
    raised = runner_hand_guide(person(index=(.6, .37), second=(.4, .46)), ready)
    assert raised.command == "JUMP"
    between_lines = runner_hand_guide(person(index=(.6, .43)), raised)
    assert between_lines.command == "JUMP"
    ready = runner_hand_guide(person(index=(.6, .47)), between_lines)
    assert ready.command is None
    lowered = runner_hand_guide(person(index=(.6, .56)), ready)
    assert lowered.command == "CROUCH"
    assert lowered.neutral == .50


@pytest.mark.parametrize(("kind", "hand_y", "survives"), [
    ("cactus", .37, True),
    ("cactus", .56, False),
    ("flyer", .56, True),
    ("flyer", .46, False),
])
def test_runner_obstacles_follow_the_tracked_hand_height(kind, hand_y, survives):
    round_ = Round(GAMES[2], [1], 1, 1, 7)
    round_.countdown = 0
    runner = round_.runner
    runner.next_spawn = 100
    runner.obstacles = [Obstacle(Runner.X + .14, kind)]
    tracker = Tracker()
    guide = runner_hand_guide(person(index=(.5, .46)), None)
    for frame in range(1, 65):
        now = frame / 120
        snap = tracker.update(now, [person(index=(.5, hand_y))], smooth_hands=False)
        guide = runner_hand_guide(snap.players[0], guide)
        actions = [Action(guide.command, 1)] if guide.command else []
        round_.update(1 / 120, actions, {1})
    assert round_.done is not survives
    assert runner.speed > runner.speed_at(0)


def test_runner_locks_first_hand_after_countdown_and_keeps_it_after_pause():
    console = Console(Store(":memory:"))
    console.index = 2
    console.start_round([1])
    console.round.countdown = .05
    tracker = Tracker(smoothing=1)

    def update(now, hand):
        console.update(tracker.update(now, [person(index=hand)]), .05)

    update(.05, (.5, .20))
    update(.10, None)
    assert console.round.elapsed == 0
    update(.15, (.5, .56))
    assert console.round.runner.hand_guide.neutral == pytest.approx(.60)
    console.go("pause")
    console.dispatch("resume")
    update(.20, (.5, .42))
    assert console.round.runner.hand_guide.neutral == pytest.approx(.60)
    assert console.round.runner.height > 0


def test_held_point_jumps_once_and_new_point_jumps_again():
    runner = Runner(1, Random(7))
    runner.next_spawn = 100
    for frame in range(1, 101):
        runner.update(frame / 100, .01, {"JUMP"})
    assert runner.height == 0
    runner.update(1.01, .01, set())
    runner.update(1.02, .01, {"JUMP"})
    assert runner.height > 0


def test_live_runner_publishes_hand_frames_even_when_pose_is_blocked(monkeypatch):
    times = iter((0, .001, .008, .009, .033, .034, .041, .042, .066, .067, .074, .075))
    monkeypatch.setattr(camera, "monotonic", lambda: next(times))
    monkeypatch.setattr(camera, "fit_frame", lambda cv, frame, w, h: frame)
    monkeypatch.setattr(camera, "observations", lambda poses, hands, fast: hands)
    frames = iter((1, 2, 3))
    capture = SimpleNamespace(read=lambda: (True, next(frames)))
    cv = SimpleNamespace(COLOR_BGR2RGB=1, cvtColor=lambda frame, mode: frame)
    mp = SimpleNamespace(ImageFormat=SimpleNamespace(SRGB=1), Image=lambda **kw: kw["data"])
    pose_frames, hand_frames, results = [], [], []
    release_pose = Event()
    pose_finished = Event()

    def detect_pose(frame, stamp):
        pose_frames.append(frame)
        release_pose.wait(timeout=2)
        pose_finished.set()
        return SimpleNamespace(pose_landmarks=[frame])

    def detect_hand(frame, stamp):
        hand_frames.append(frame)
        return frame

    source = camera.Camera.__new__(camera.Camera)
    source.runner_mode = True
    source.settings = "Low", False
    def publish(timeout):
        results.append(source.latest[2])
        if len(results) == 3:
            assert not pose_finished.is_set()
            release_pose.set()

    source.stop = SimpleNamespace(is_set=lambda: len(results) == 3, wait=publish)
    normal_hands = SimpleNamespace()
    source.read_frames(cv, mp, capture, SimpleNamespace(detect_for_video=detect_pose),
                       normal_hands, SimpleNamespace(detect_for_video=detect_hand), recorded=False)

    assert pose_frames == [1]
    assert hand_frames == results == [1, 2, 3]
