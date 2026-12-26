from dataclasses import dataclass, replace
from math import dist, isfinite

from .tracking import Point


@dataclass(frozen=True)
class Action:
    name: str
    player: int
    point: Point = (0, 0)
    amount: float = 0
    end: Point | None = None
    body_part: str = ""


class Navigation:
    PINCH_HOLD = .07
    RELEASE_HOLD = .035
    TARGET_SLOP = .045

    def __init__(self):
        self.reset()

    def reset(self):
        self.owner = None
        self.last_sample = None
        self.cursor = None
        self.clear_pinch()
        self.dwell_key = None
        self.dwell_since = 0
        self.dwell_fired = False
        self.dwell_armed = False
        self.progress = 0

    def clear_pinch(self):
        self.open_point = None
        self.anchor = None
        self.target = None
        self.started = 0
        self.release_since = None
        self.drag = None
        self.last = None
        self.progress = 0

    def update(self, snapshot, hit, bounds, selection, threshold=.50, *, scroll=True, browse=True):
        hands = {(p.ident, h.side): h for p in snapshot.players for h in p.hands}
        if not hands:
            self.reset()
            return []
        if self.owner not in hands:
            self.reset()
            self.owner = min(hands, key=lambda owner: (owner[0], owner[1] != "right"))
        player, _ = self.owner
        if snapshot.time == self.last_sample:
            return [Action("POINT", player, self.cursor)]
        self.last_sample = snapshot.time
        hand = hands[self.owner]
        x, y = hand.index
        left, top, right, bottom = bounds
        point = ((x - left) / (right - left), (y - top) / (bottom - top))
        point = tuple(max(0, min(1, v)) for v in point)
        now = snapshot.time
        key = hit(point)
        self.cursor = point
        if selection == "dwell":
            actions = [Action("POINT", player, point)]
            if not key:
                self.dwell_armed = True
            if self.dwell_key != key:
                if self.dwell_key is not None:
                    self.dwell_armed = True
                self.dwell_key, self.dwell_since, self.dwell_fired = key, now, False
            self.progress = min(1, (now - self.dwell_since) / .95) if key else 0
            if key and self.dwell_armed and self.progress >= 1 and not self.dwell_fired:
                self.dwell_fired = True
                actions.append(Action("SELECT", player, point))
            return actions
        ratio = hand.pinch_ratio()
        release_threshold = threshold * 1.4
        action = None
        if not isfinite(ratio):
            self.clear_pinch()
        elif self.anchor is None:
            if ratio >= release_threshold:
                self.open_point = point
            elif ratio <= threshold and self.open_point is not None:
                self.anchor, self.last, self.started = point, point, now
                previous = self.open_point
                if hit(previous) and dist(previous, point) <= self.TARGET_SLOP:
                    self.target = previous
                elif key:
                    self.target = point
        elif ratio >= release_threshold:
            if self.release_since is None:
                self.release_since = now
            elif now - self.release_since >= self.RELEASE_HOLD:
                target_key = hit(self.target) if self.target is not None else None
                within_target = key == target_key or (
                    key is None and self.target is not None
                    and dist(point, self.target) <= self.TARGET_SLOP)
                if (self.drag is None and target_key and within_target
                        and self.release_since - self.started >= self.PINCH_HOLD):
                    action = Action("SELECT", player, self.target)
                self.clear_pinch()
                self.open_point = point
        else:
            self.release_since = None
            dx, dy = point[0] - self.anchor[0], point[1] - self.anchor[1]
            if self.drag is None:
                if browse and abs(dx) > .10 and abs(dx) > abs(dy):
                    self.drag = "browse"
                    action = Action("BROWSE_RIGHT" if dx < 0 else "BROWSE_LEFT", player)
                elif scroll and abs(dy) > .055 and abs(dy) >= abs(dx):
                    self.drag = "scroll"
            if self.drag == "scroll":
                action = Action("SCROLL", player, amount=self.last[1] - point[1])
                self.last = point
        if self.anchor is not None and self.drag is None and self.target is not None:
            target_key = hit(self.target)
            if target_key and (key == target_key or dist(point, self.target) <= self.TARGET_SLOP):
                self.cursor = self.target
                self.progress = min(1, (now - self.started) / self.PINCH_HOLD)
            else:
                self.progress = 0
        else:
            self.progress = 0
        actions = [Action("POINT", player, self.cursor)]
        if action is not None:
            actions.append(action)
        return actions


BODY_SEGMENTS = (
    (0, 7, "Head"), (0, 8, "Head"), (0, 11, "Neck"), (0, 12, "Neck"),
    (11, 13, "Arm"), (13, 15, "Forearm"),
    (12, 14, "Arm"), (14, 16, "Forearm"),
    (15, 17, "Hand"), (15, 19, "Hand"), (15, 21, "Hand"),
    (16, 18, "Hand"), (16, 20, "Hand"), (16, 22, "Hand"),
    (11, 23, "Torso"), (12, 24, "Torso"), (23, 24, "Hip"),
    (23, 25, "Leg"), (25, 27, "Leg"), (27, 29, "Foot"), (29, 31, "Foot"),
    (24, 26, "Leg"), (26, 28, "Leg"), (28, 30, "Foot"), (30, 32, "Foot"),
)
BODY_PARTS = (
    ("Head",) * 11 + ("Shoulder",) * 2 + ("Elbow",) * 2 + ("Hand",) * 8
    + ("Hip",) * 2 + ("Knee",) * 2 + ("Ankle",) * 2 + ("Foot",) * 4
)


@dataclass(frozen=True)
class RunnerHandGuide:
    raised: float
    neutral: float
    lowered: float
    hands: tuple[tuple[str, float], ...]
    control_side: str
    command: str | None
    armed: bool = True
    last_move: str | None = None
    neutral_since: float | None = None


def runner_hand_guide(player, previous, finished=None, *, now=0):
    hands = {hand.side: hand.palm[1] for hand in player.hands if 0 <= hand.palm[1] <= 1}
    visible = tuple(hands.items())
    if previous is None:
        if not hands:
            return None
        shoulder = (player.shoulders[0][1] + player.shoulders[1][1]) / 2
        torso_span = max(.06, player.center[1] - shoulder)
        chest = shoulder + torso_span * .5
        side = min(hands, key=lambda key: (abs(hands[key] - chest), key != "right"))
        neutral = hands[side]
        travel = max(.018, min(.038, torso_span * .30))
        return RunnerHandGuide(max(0, neutral - travel), neutral, min(1, neutral + travel),
                               visible, side, None)

    y = hands.get(previous.control_side)
    if y is None:
        return replace(previous, hands=visible, command=None, armed=False, neutral_since=None)

    neutral = previous.neutral
    deadzone_top = (previous.raised + neutral) / 2
    deadzone_bottom = (previous.lowered + neutral) / 2
    if deadzone_top <= y <= deadzone_bottom:
        since = now if previous.neutral_since is None else previous.neutral_since
        last_move = None if now - since >= .10 else previous.last_move
        return replace(previous, hands=visible, command=None, armed=True,
                       last_move=last_move, neutral_since=since)

    command = previous.command
    if previous.armed:
        if y < previous.raised:
            command = "JUMP"
        elif y > previous.lowered:
            command = "CROUCH"
        if command and previous.last_move and command != previous.last_move:
            return replace(previous, hands=visible, command=None, armed=False,
                           neutral_since=None)
    elif (command == finished or (command == "JUMP" and y > neutral)
          or (command == "CROUCH" and y < neutral)):
        command = None
    return replace(previous, hands=visible, command=command,
                   armed=previous.armed and command is None,
                   last_move=command or previous.last_move, neutral_since=None)


class Gameplay:
    def __init__(self):
        self.reset()

    def reset(self):
        self.pause_since = None
        self.pause_ready = False

    def update(self, snapshot, participants, enabled, *, pose_pause=False):
        actions = []
        overhead = False
        for p in snapshot.players:
            if p.ident not in participants:
                continue
            if "BODY" in enabled:
                left, right = p.shoulders
                midpoint = ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2)
                actions.append(Action("BODY", p.ident, p.center, end=midpoint, body_part="Torso"))
                actions.append(Action("BODY", p.ident, left, end=right, body_part="Shoulder"))
                if not p.body:
                    actions.append(Action("BODY", p.ident, p.head, body_part="Head"))
                for point, part in zip(p.body, BODY_PARTS):
                    if point is not None:
                        actions.append(Action("BODY", p.ident, point, body_part=part))
                for start, end, part in BODY_SEGMENTS:
                    if end >= len(p.body):
                        continue
                    a, b = p.body[start], p.body[end]
                    if a is not None and b is not None:
                        actions.append(Action("BODY", p.ident, a, end=b, body_part=part))
            overhead |= len(p.hands) == 2 and all(h.index[1] < p.head[1] - .04 for h in p.hands)
            if pose_pause and len(p.body) > 16:
                overhead |= all(p.body[i] is not None and p.body[i][1] < p.head[1] - .04
                                for i in (15, 16))
            for hand in p.hands:
                if "BODY" in enabled:
                    for start, end in ((hand.index, hand.palm), (hand.palm, hand.wrist),
                                       (hand.thumb, hand.palm)):
                        actions.append(Action("TOUCH", p.ident, start, end=end, body_part="Hand"))
                else:
                    actions.append(Action("TOUCH", p.ident, hand.index))
        if overhead and self.pause_ready:
            if self.pause_since is None:
                self.pause_since = snapshot.time
            if snapshot.time - self.pause_since >= 1:
                return [Action("PAUSE", 0)]
        elif not overhead:
            self.pause_since = None
            self.pause_ready = True
        return [a for a in actions if a.name in enabled]


class InputContext:
    def __init__(self):
        self.navigation = Navigation()
        self.gameplay = Gameplay()
        self.mode = "navigation"

    def switch(self, mode):
        self.mode = mode
        self.navigation.reset()
        self.gameplay.reset()
