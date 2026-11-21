"""Hands-free pointing calibration from normalized tracking snapshots."""
from math import dist
from statistics import median


class AutoCalibration:
    PROMPTS = (
        "Stand centered in the preview and point comfortably toward the middle.",
        "Point toward the upper-left of your comfortable reach.",
        "Point toward the lower-right of your comfortable reach.",
    )
    HOLD = .65
    MIN_SPAN = .22

    def __init__(self):
        self.points = []
        self.samples = []
        self.owner = None
        self.last_time = None
        self.pointer = None
        self.progress = 0
        self.hint = "Show your pointing hand in the camera."

    @property
    def bounds(self):
        return [*self.points[1], *self.points[2]] if len(self.points) == 3 else None

    def valid_position(self, point):
        x, y = point
        if not self.points:
            return .30 <= x <= .70 and .28 <= y <= .72
        center_x, center_y = self.points[0]
        if len(self.points) == 1:
            return x <= center_x - .10 and y <= center_y - .10
        upper_x, upper_y = self.points[1]
        return (x >= center_x + .10 and y >= center_y + .10
                and x - upper_x >= self.MIN_SPAN and y - upper_y >= self.MIN_SPAN)

    def clear_hold(self):
        self.samples.clear()
        self.progress = 0

    def update(self, snapshot):
        if self.bounds is not None or snapshot.time == self.last_time:
            return
        now = snapshot.time
        if self.last_time is not None and now - self.last_time > .30:
            self.clear_hold()
        self.last_time = now
        hands = {(p.ident, h.side): h for p in snapshot.players for h in p.hands}
        if not hands:
            self.pointer = None
            self.hint = "Show your pointing hand in the camera."
            self.clear_hold()
            return
        if self.owner not in hands:
            if self.owner is not None:
                self.points.clear()
                self.clear_hold()
            self.owner = min(hands, key=lambda owner: (owner[0], owner[1] != "right"))
        point = self.pointer = tuple(max(0, min(1, v)) for v in hands[self.owner].index)
        if not self.valid_position(point):
            self.hint = "Move to the requested position."
            self.clear_hold()
            return
        if self.samples and dist(point, self.samples[0][1]) > .04:
            self.clear_hold()
        self.samples.append((now, point))
        self.hint = "Hold still until the bar fills."
        self.progress = min(1, (now - self.samples[0][0]) / self.HOLD)
        if self.progress == 1 and len(self.samples) >= 4:
            self.points.append(tuple(median(p[axis] for _, p in self.samples) for axis in (0, 1)))
            self.clear_hold()
            self.hint = "Position captured."
