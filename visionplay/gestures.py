from dataclasses import dataclass
from math import dist, isfinite

from .tracking import Point


@dataclass(frozen=True)
class Action:
    name: str
    player: int
    point: Point = (0, 0)
    amount: float = 0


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


class Gameplay:
    def __init__(self):
        self.reset()

    def reset(self):
        self.closed = set()
        self.pause_since = None

    def update(self, snapshot, participants, enabled):
        actions, closed = [], set()
        overhead = False
        for p in snapshot.players:
            if p.ident not in participants:
                continue
            actions.append(Action("BODY", p.ident, p.center))
            actions.append(Action("HEAD", p.ident, p.head))
            overhead |= len(p.hands) == 2 and all(h.index[1] < p.head[1] - .04 for h in p.hands)
            for hand in p.hands:
                actions.append(Action("TOUCH", p.ident, hand.index))
                key = p.ident, hand.side
                if dist(hand.index, hand.thumb) < .026:
                    closed.add(key)
                elif key in self.closed:
                    actions.append(Action("CAST", p.ident, hand.index))
        self.closed = closed
        if overhead:
            if self.pause_since is None:
                self.pause_since = snapshot.time
            if snapshot.time - self.pause_since >= 1:
                return [Action("PAUSE", 0)]
        else:
            self.pause_since = None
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
