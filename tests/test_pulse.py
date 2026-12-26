from dataclasses import replace

import pytest

from visionplay.console import Console
from visionplay.pulse import Pulse, Target
from visionplay.simulation import person
from visionplay.storage import Store
from visionplay.tracking import Snapshot

NEUTRAL = {
    0: (.50, .12), 11: (.43, .25), 12: (.57, .25), 13: (.42, .37), 14: (.58, .37),
    15: (.41, .49), 16: (.59, .49), 23: (.45, .50), 24: (.55, .50),
    25: (.45, .67), 26: (.55, .67), 27: (.45, .87), 28: (.55, .87),
    31: (.44, .90), 32: (.56, .90),
}
MOVES = {
    "left": {13: (.36, .26), 15: (.26, .25)},
    "right": {14: (.64, .26), 16: (.74, .25)},
    "reward": {15: (.42, .11)},
    "double_reward": {15: (.42, .11), 16: (.58, .11)},
    "duck": {0: (.50, .23), 11: (.43, .36), 12: (.57, .36),
             23: (.45, .59), 24: (.55, .59), 25: (.38, .69), 26: (.62, .69)},
    "heel": {27: (.45, .81), 28: (.55, .81)},
    "left_bend": {15: (.38, .28)},
    "right_bend": {16: (.62, .28)},
    "extend": {13: (.36, .25), 14: (.64, .25), 15: (.26, .25), 16: (.74, .25)},
    "left_knee": {25: (.45, .48), 27: (.47, .74)},
    "right_knee": {26: (.55, .48), 28: (.53, .74)},
}


def player(changes=None):
    pose = {**NEUTRAL, **(changes or {})}
    return replace(person(), ident=1, body=tuple(pose.get(i) for i in range(33)),
                   head=pose[0], shoulders=(pose[11], pose[12]))


def calibrated(low_impact=False):
    pulse = Pulse(120, low_impact)
    for i in range(16):
        pulse.update(i * .05, player(), .05)
    assert pulse.calibrated
    pulse.countdown = 0
    pulse.next_beat = 999
    return pulse


def feed(pulse, start, changes, frames=8):
    for i in range(frames):
        pulse.update(start + i * .05, player(changes), .05)


@pytest.mark.parametrize("kind", ["left", "right", "reward", "double_reward", "duck", "jump", "heel"])
def test_collectibles_and_obstacle_poses(kind):
    pulse = calibrated(low_impact=kind == "heel")
    cue = "jump" if kind == "heel" else kind
    pulse.targets = [Target(cue, .30, 1.6, .30)]
    feed(pulse, .80, None, frames=3)
    jump = {i: (x, y - .085) for i, (x, y) in NEUTRAL.items()}
    feed(pulse, .95, jump if kind == "jump" else MOVES[kind])
    assert pulse.combo == 1
    assert pulse.avoided == int(cue in ("duck", "jump"))
    assert pulse.coins == int(cue in ("left", "right"))
    assert pulse.rewards == int(cue in ("reward", "double_reward"))


@pytest.mark.parametrize("kind", ["left_bend", "right_bend", "extend", "squat", "left_knee", "right_knee"])
def test_completed_exercise_cycle_is_counted_once_and_scores(kind):
    pulse = calibrated()
    pulse.targets = [Target(kind, .50, 1.6, .35)]
    feed(pulse, .80, MOVES["duck" if kind == "squat" else kind])
    assert pulse.reps[kind] == 0
    feed(pulse, 1.20, None)
    assert pulse.reps[kind] == 1
    assert pulse.exercise_hits == 1
    assert pulse.active_time > 0


def test_tracking_loss_discards_partial_cycles_and_freezes_fitness_and_targets():
    pulse = calibrated()
    pulse.targets = [Target("duck", .45, 1.6, .15)]
    feed(pulse, .80, MOVES["left_bend"])
    before = pulse.elapsed, pulse.active_time
    for i in range(20):
        pulse.update(1.20 + i * .05, None, .05)
    assert (pulse.elapsed, pulse.active_time) == before
    assert pulse.attempts == 0
    feed(pulse, 2.20, None)
    assert pulse.reps["left_bend"] == 0
    assert pulse.attempts == 1
    assert pulse.energy == 88


def test_pose_on_reacquisition_cannot_collect_a_coin():
    pulse = calibrated()
    feed(pulse, .80, None, frames=2)
    pulse.update(.90, None, .05)
    pulse.targets = [Target("left", .30, 1.6, .30)]
    feed(pulse, .95, MOVES["left"])
    assert pulse.coins == 0


def test_pulse_lobby_requires_full_body_before_joining():
    console = Console(Store(":memory:"))
    console.index = 3
    console.dispatch("solo")
    for i in range(20):
        head_and_hand_only = replace(person(index=(.5, .1)), ident=1)
        console.update(Snapshot(i * .05, (head_and_hand_only,)), .05)
    assert console.scene == "lobby"
    for i in range(20, 40):
        console.update(Snapshot(i * .05, (player({15: (.42, .09)}),)), .05)
    assert console.scene == "game"
    assert not console.round.pulse.calibrated


def test_stages_depend_on_performance():
    pulse = calibrated()
    for _ in range(6):
        pulse.record("left", 0.0, .30)
    assert pulse.stage == 1
    for _ in range(8):
        pulse.record("left", None, .30)
    assert pulse.stage == 0
    assert pulse.best_combo == 6


def test_fitness_history_persists_and_clears_only_pulse_rush(tmp_path):
    db = tmp_path / "visionplay.sqlite"
    store = Store(db)
    console = Console(store)
    console.index = 3
    console.start_round([1])
    pulse = console.round.pulse
    pulse.score, pulse.coins = 500, 50
    console.update(Snapshot(0, (player(),)), .05)
    console.go("pause")
    console.update(Snapshot(.5), .5)
    assert pulse.active_time == 0
    console.dispatch("pulse_finish")
    store.save_round("balloon", "Guest", "balloon", {1: 50})
    store.db.close()
    reopened = Store(db)
    _, entry = reopened.fitness_history("Guest")[0]
    assert entry["total"] == .6
    assert "First 50 Coins" in entry["badges"]
    assert reopened.best("pulse") == [("Guest", 500)]
    reopened.clear_fitness("Guest")
    assert reopened.fitness_history("Guest") == reopened.best("pulse") == []
    assert reopened.best("balloon") == [("Guest", 50)]
