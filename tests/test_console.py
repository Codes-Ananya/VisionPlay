from dataclasses import replace
from types import SimpleNamespace

import pytest

from visionplay.camera import observations
from visionplay.console import Console
from visionplay.games import GAMES, Item, Round
from visionplay.gestures import Action, Navigation
from visionplay.simulation import Script, person
from visionplay.storage import Store
from visionplay.tracking import Snapshot, Tracker


class Driver:
    def __init__(self):
        self.store = Store(":memory:")
        self.console = Console(self.store, duration=1.5)
        self.tracker = Tracker(smoothing=1)
        self.now = 0
        self.frames = []

    def hold(self, seconds, *players):
        self.frames.append({"at": round(self.now, 4), "players": players})
        for _ in range(round(seconds * 20)):
            self.step(self.now, players)
            self.now += .05

    def step(self, now, players):
        snap = self.tracker.update(now, [person(**p) for p in players])
        self.console.update(snap, .05)

    def click(self, key):
        control = next(c for c in self.console.controls() if c.key == key)
        x, y, w, h = control.box
        hand = [x + w / 2, y + h / 2]
        self.hold(.15, {"index": hand})
        self.hold(.25, {"index": hand, "pinch": True})
        self.hold(.15, {"index": hand})

    def lobby(self, duo=False):
        p1 = {"x": .35, "index": [.35, .20]}
        p2 = {"x": .73, "index": [.73, .20]}
        self.hold(.85, p1, *([p2] if duo else []))
        assert self.console.scene == "game"
        p1 = {"x": .35}
        runner = self.console.round.runner
        if runner is not None:
            p1["index"] = [.35, .51]
        self.hold(3.25 if runner is not None else 3.2, p1, *([{"x": .73}] if duo else []))
        assert self.console.round.items or self.console.round.runner.obstacles

    def session(self):
        c = self.console
        self.click("home")
        self.click("solo")
        self.lobby()
        item = c.round.items[0]
        self.hold(.15, {"x": .35, "second": item.point})
        assert max(c.round.scores.values()) == 10
        self.hold(1.20, {"x": .35, "index": [.35, .18], "second": [.28, .18]})
        assert c.scene == "pause"
        self.click("resume")
        self.hold(1.5, {"x": .35})
        assert c.scene == "results"
        assert c.store.best("balloon") == [("Guest", 10)]
        self.click("home")
        self.click("prev")
        self.click("prev")
        assert c.game.key == "runner"
        self.click("solo")
        self.lobby()
        self.hold(3, {"x": .35})
        assert c.scene == "results"
        assert c.store.best("runner")[0][1] > 0
        self.click("home")
        assert c.scene == "home" and c.round is None
        return c


def test_full_console():
    Driver().session()


def test_calibration_playground_and_profiles():
    d = Driver()
    d.click("profiles")
    d.click("new")
    d.click("char:A")
    d.click("save_name")
    assert d.console.profile == "A"
    d.click("calibration")
    for _ in range(3):
        d.click("advance")
    d.click("corner")
    d.hold(2.6, {"index": [.1, .12]})
    d.click("corner")
    d.hold(2.6, {"index": [.9, .95]})
    assert d.console.bounds == [.1, .12, .9, .95]
    # Return to default coordinates for the rest of this UI driver.
    for _ in range(5):
        d.console.dispatch("advance")
    assert d.store.get("A", "bounds", []) == [.1, .12, .9, .95]
    d.console.bounds = [0, 0, 1, 1]
    d.click("settings")
    d.click("playground")
    d.hold(.15, {"index": [.5, .77]})
    d.hold(.2, {"index": [.5, .77], "pinch": True})
    d.hold(.2, {"index": [.5, .62], "pinch": True})
    d.hold(.15, {"index": [.5, .62]})
    assert d.console.scroll > 0
    d.click("modal")
    d.click("confirm")
    assert d.console.message == "Confirmed"


def test_tracking_smoothing_and_loss():
    tracker = Tracker(smoothing=.5)
    p = tracker.update(0, [person(index=(.2, .3))]).players[0]
    q = tracker.update(.1, [person(index=(.4, .3))]).players[0]
    assert q.ident == p.ident and q.hands[0].index == pytest.approx((.3, .3))
    assert not tracker.update(.2, [person(confidence=.3)]).players
    assert tracker.update(.3, [person()]).players[0].ident == p.ident
    assert tracker.update(2, [person()]).players[0].ident != p.ident


def test_context_reset_invalidates_pending_pinch():
    d = Driver()
    d.hold(.2, {"index": [.36, .70]})
    d.hold(.3, {"index": [.36, .70], "pinch": True})
    d.console.go("welcome")
    d.hold(.2, {"index": [.36, .70]})
    assert d.console.scene == "welcome"


def test_tracking_loss_invalidates_pending_pinch():
    d = Driver()
    d.hold(.2, {"index": [.36, .70]})
    d.hold(.3, {"index": [.36, .70], "pinch": True})
    d.hold(.2)
    d.hold(.2, {"index": [.36, .70]})
    assert d.console.scene == "welcome"


def test_dwell_and_horizontal_browse():
    nav, tracker = Navigation(), Tracker(smoothing=1)
    def update(now, point, pinch=False, selection="pinch"):
        return [a.name for a in nav.update(
            tracker.update(now, [person(index=point, pinch=pinch)]),
            lambda p: "target" if p[0] > .2 else None, [0, 0, 1, 1], selection)]
    assert update(0, (.1, .5), selection="dwell") == ["POINT"]
    assert "SELECT" not in update(.2, (.5, .5), selection="dwell")
    assert "SELECT" in update(1.2, (.5, .5), selection="dwell")
    assert "SELECT" not in update(1.3, (.5, .5), selection="dwell")
    nav.reset()
    update(2, (.6, .6))
    update(2.1, (.6, .6), True)
    assert "BROWSE_RIGHT" in update(2.3, (.4, .6), True)
    assert "SELECT" not in update(2.5, (.4, .6))


def test_source_timing():
    src = Script([{"at": 0, "players": []},
                  {"at": .1, "latency": .125, "players": [{"x": .2}, {"x": .7}]}])
    assert not src.read(.2)
    assert len(src.read(.23)) == 2


def test_hand_association_two_poses():
    def landmarks(count, x, y):
        return [SimpleNamespace(x=x, y=y, visibility=.9) for _ in range(count)]
    pose = SimpleNamespace(pose_landmarks=[landmarks(33, .25, .5), landmarks(33, .75, .5)])
    hand = SimpleNamespace(hand_landmarks=[landmarks(21, .76, .5), landmarks(21, .23, .5)])
    one, two = observations(pose, hand)
    assert one.hands[0].index[0] == .23 and two.hands[0].index[0] == .76


def test_balloon_tie_and_alternating_goalkeeper():
    balloon = Round(GAMES[0], (1, 2), 1, 1, 5)
    balloon.countdown, balloon.next_spawn = 0, 20
    balloon.items = [Item(.5, .5, 0)]
    balloon.update(.05, [Action("TOUCH", 2, (.5, .5)), Action("TOUCH", 1, (.5, .5))],
                   {1, 2})
    assert balloon.scores == {1: 10, 2: 0}
    goal = Round(GAMES[1], (1, 2), .25, 1, 7)
    goal.countdown = 0
    goal.update(.26, [], {1})
    assert goal.active == (2,) and goal.countdown == 3
    goal.countdown = 0
    goal.update(.26, [], {2})
    assert goal.done and goal.winners == (1, 2)


@pytest.mark.parametrize(("target", "label"), [
    ((.25, .28), "Hand save!"),
    ((.45, .40), "Head save!"),
    ((.57, .54), "Torso save!"),
    ((.68, .60), "Forearm save!"),
    ((.64, .80), "Leg save!"),
    ((.80, .54), None),
])
def test_goalkeeper_deflects_and_labels_contact(target, label):
    console = Console(Store(":memory:"))
    console.index = 1
    keeper = replace(person(x=.5, y=.64, index=(.25, .21)), ident=1)
    body = [None] * 33
    body[3] = (.45, .42)
    body[12], body[14], body[16] = (.57, .54), (.68, .60), (.72, .69)
    body[24], body[26], body[28] = (.57, .69), (.62, .77), (.66, .89)
    keeper = replace(keeper, body=tuple(body))
    console.start_round([1])
    round_ = console.round
    round_.countdown, round_.next_spawn = 0, 20
    ball = Item(*target, born=0, velocity=.43)
    round_.items = [ball]

    console.update(Snapshot(.05, (keeper,)), .05)

    score = 10 if label else 0
    assert round_.scores == {1: score}
    assert [effect[2] for effect in round_.effects] == ([label] if label else [])
    assert round_.items == [ball]
    contact = ball.point
    console.update(Snapshot(.10, (keeper,)), .05)
    assert round_.scores == {1: score}
    if score:
        assert ball.deflected and ball.y < contact[1] and ball.x != contact[0]
        for frame in range(3, 50):
            console.update(Snapshot(frame * .05, (keeper,)), .05)
        assert round_.items == []


def test_store_persists_and_validates_configuration(tmp_path):
    db = tmp_path / "app.sqlite"
    a = Store(db)
    a.add_profile("Jules")
    a.put("Guest", "difficulty", 999)
    a.save_round("match", "Jules", "magic", {3: 10})
    a.save_round("match", "Jules", "magic", {3: 20})
    a.db.close()
    b = Store(db)
    assert "Jules" in b.profiles()
    assert b.best("magic") == [("Jules", 10)]
    assert Console(b).difficulty == 1


def test_round_resumes_after_tracking_loss():
    driver = Driver()
    driver.click("home")
    driver.click("solo")
    driver.lobby()
    round_ = driver.console.round
    player = round_.participants[0]
    round_.scores[player] = 10
    before = round_.elapsed
    driver.hold(4.25)
    assert driver.console.scene == "game"
    assert round_.elapsed == before
    driver.hold(.05, {"x": .55})
    assert driver.console.round_tracks[player] != player
    assert driver.console.round is round_
    assert round_.elapsed > before
    assert round_.scores == {player: 10}


def test_round_recovers_both_players_in_spatial_order():
    driver = Driver()
    driver.click("home")
    driver.click("duo")
    driver.lobby(duo=True)
    console = driver.console
    first, second = console.round.participants
    driver.hold(2)
    driver.hold(.20, {"x": .73, "index": [1, 1]}, {"x": .35, "index": [0, 1]})
    assert [p.ident for p in console.snapshot.players] == [first, second]
    assert [p.center[0] for p in console.snapshot.players] == [.35, .73]


def test_solo_joins_foreground_and_ignores_background_gestures():
    console = Console(Store(":memory:"))
    console.dispatch("solo")
    background = replace(person(x=.75, index=(.75, .20), second=(.80, .20)),
                         ident=1, shoulders=((.71, .45), (.79, .45)))
    foreground = replace(person(x=.35), ident=2)
    raised = replace(foreground, hands=person(index=(.35, .20), second=(.28, .20)).hands)

    def update(now, *players):
        console.update(Snapshot(now, players), .05)

    update(0, background, foreground)
    update(.8, background, foreground)
    assert console.scene == "lobby"

    update(.9, background, raised)
    update(1.65, background, raised)
    assert console.round.participants == (2,)
    update(1.7, background, raised)
    update(2.8, background, raised)
    assert console.scene == "game"

    update(2.9, background, foreground)
    update(4, background, foreground)
    countdown = console.round.countdown
    update(6, background)
    assert console.round.countdown == countdown
    update(6.1, background, replace(foreground, ident=3))
    assert console.round.countdown < countdown
