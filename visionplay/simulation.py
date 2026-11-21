"""Deterministic source with timestamped frame delivery."""
from bisect import bisect_right

from .tracking import Hand, Person


def person(x=.5, y=.55, index=None, pinch=False, second=None, confidence=1, head=None):
    def hand(point, side, closed):
        a, b = point
        return Hand(point, (a + (.006 if closed else .055), b), (a, b + .07),
                    (a, b + .04), confidence, side)

    hands = []
    if index is not None:
        hands.append(hand(tuple(index), "right", pinch))
    if second is not None:
        hands.append(hand(tuple(second), "left", False))
    return Person((x, y), tuple(head) if head else (x, y - .20),
                  ((x - .07, y - .1), (x + .07, y - .1)), tuple(hands), confidence)


class Script:
    def __init__(self, frames):
        self.frames = sorted(frames, key=lambda f: f["at"] + f.get("latency", 0))
        self.times = [f["at"] + f.get("latency", 0) for f in self.frames]

    def read(self, now):
        i = bisect_right(self.times, now) - 1
        return tuple(person(**p) for p in self.frames[i]["players"]) if i >= 0 else ()
