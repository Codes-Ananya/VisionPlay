from concurrent.futures import ThreadPoolExecutor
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
from visionplay.tracking import Snapshot, Tracker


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
    ready = runner_hand_guide(person(index=(.6, .47)), between_lines, now=.15)
    assert ready.command is None
    ready = runner_hand_guide(person(index=(.6, .47)), ready, now=.26)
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
    monkeypatch.setattr(camera, "fit_frame", lambda cv, frame, w, h: frame)
    monkeypatch.setattr(camera, "observations", lambda poses, hands, fast: hands)
    frames = iter((1, 2, 3))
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
    source.latest = None

    def stopped():
        if source.latest is not None:
            results.append(source.latest[2])
        if len(results) == 3:
            assert not pose_finished.is_set()
            release_pose.set()
            return True
        return False

    def read():
        frame = next(frames)
        return True, frame, frame / 30

    source.stop = SimpleNamespace(is_set=stopped)
    normal_hands = SimpleNamespace()
    with ThreadPoolExecutor(max_workers=1) as executor:
        poses = camera.PoseStream(SimpleNamespace(detect_for_video=detect_pose), executor)
        source.process_frames(cv, mp, read, poses, normal_hands,
                              SimpleNamespace(detect_for_video=detect_hand), recorded=False)

    assert pose_frames == [1]
    assert hand_frames == results == [1, 2, 3]


def test_live_capture_discards_old_frames():
    frames = iter(((True, 1), (True, 2), (True, 3), (False, None)))
    capture = SimpleNamespace(read=lambda: next(frames))
    with camera.LiveFrames(capture, Event()) as stream:
        assert stream.closed.wait(1)
        assert stream.read()[:2] == (True, 3)
        assert stream.read()[:2] == (False, None)


def test_small_hand_raise_jumps_on_first_update():
    console = Console(Store(":memory:"))
    console.index = 2
    console.start_round([1])
    console.round.countdown = 0
    tracker = Tracker()
    console.update(tracker.update(0, [person(index=(.5, .46))], smooth_hands=False), .016)
    console.update(tracker.update(.016, [person(index=(.5, .425))], smooth_hands=False), .016)
    assert console.round.runner.height > 0
    console.update(tracker.update(.032, [person(index=(.5, .495))], smooth_hands=False), .016)
    assert not console.round.runner.crouching
    console.update(tracker.update(.048, [person(index=(.5, .46))], smooth_hands=False), .016)
    console.update(tracker.update(.064, [person(index=(.5, .495))], smooth_hands=False), .016)
    assert not console.round.runner.crouching
    console.update(tracker.update(.080, [person(index=(.5, .46))], smooth_hands=False), .016)
    console.update(tracker.update(.192, [person(index=(.5, .46))], smooth_hands=False), .016)
    console.update(tracker.update(.208, [person(index=(.5, .495))], smooth_hands=False), .016)
    assert console.round.runner.height > 0 and console.round.runner.crouching


@pytest.mark.parametrize("held_y", [.37, .56])
def test_held_gesture_returns_to_neutral_after_one_move(held_y):
    console = Console(Store(":memory:"))
    console.index = 2
    console.start_round([1])
    console.round.countdown = 0
    runner = console.round.runner
    runner.next_spawn = 100
    tracker = Tracker(smoothing=1)

    def update(frame, y):
        elapsed = frame / 60
        console.update(tracker.update(elapsed, [person(index=(.5, y))]), 1 / 60)

    update(0, .46)
    update(1, held_y)
    assert runner.height > 0 or runner.crouching
    for frame in range(2, 80):
        update(frame, held_y)
    assert runner.height == 0 and not runner.crouching
    assert runner.hand_guide.command is None
    assert runner.hand_guide.neutral == pytest.approx(.50)
    assert not runner.hand_guide.armed

    opposite_y = .56 if held_y < .46 else .37
    update(80, opposite_y)
    assert runner.hand_guide.command is None
    assert runner.height == 0 and not runner.crouching

    update(81, .46)
    assert runner.hand_guide.command is None
    assert runner.hand_guide.neutral == pytest.approx(.50)
    update(82, held_y)
    assert runner.height > 0 or runner.crouching


def test_fast_runner_accepts_a_hand_ahead_of_the_body_tracker():
    points = [SimpleNamespace(x=.5, y=.5, visibility=.9) for _ in range(33)]
    points[15] = SimpleNamespace(x=.35, y=.47, visibility=.20)
    points[16] = SimpleNamespace(x=.75, y=.48, visibility=.20)
    hand = [SimpleNamespace(x=.35, y=.76) for _ in range(21)]
    pose_result = SimpleNamespace(pose_landmarks=[points])
    hand_result = SimpleNamespace(hand_landmarks=[hand])

    player, = camera.observations(pose_result, hand_result, fast=True)
    assert [(hand.side, hand.palm[1]) for hand in player.hands] == [("left", .76)]


def test_runner_loss_restarts_after_three_seconds_without_tracking_or_input():
    console = Console(Store(":memory:"))
    console.index = 2
    console.start_round([1])
    lost_round = console.round
    lost_session = console.session
    lost_round.countdown = 0
    lost_round.elapsed = 1
    lost_round.runner.distance = .5
    lost_round.runner.obstacles = [Obstacle(Runner.X, "cactus")]
    tracker = Tracker()
    console.update(tracker.update(0, [person(index=(.5, .46))]), .01)
    assert console.scene == "results"
    assert console.store.best("runner") == [("Guest", 50)]
    for frame in range(1, 30):
        console.update(Snapshot(frame / 10), .1)
    assert console.round is lost_round
    assert console.controls()[0].title == "Play again · 1"
    console.update(Snapshot(3), .1)
    assert console.scene == "game"
    assert console.session != lost_session
    assert console.round.elapsed == console.round.countdown == 0
    assert console.round.participants == (1,)
    assert console.store.best("runner") == [("Guest", 50)]
