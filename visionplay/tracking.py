"""Source-neutral observations and normalized, mirrored screen-space snapshots."""
from dataclasses import dataclass, replace
from math import dist, hypot, inf, isfinite

Point = tuple[float, float]


@dataclass(frozen=True)
class Hand:
    index: Point
    thumb: Point
    wrist: Point
    palm: Point
    confidence: float = 1
    side: str = "right"
    raw_pinch: float | None = None

    def pinch_ratio(self):
        if self.raw_pinch is not None:
            return self.raw_pinch
        # Observations are normalized to a 16:9 canvas. Compare lengths in the
        # same units, before the cursor smoothing can blur an open or close.
        span = hypot((self.palm[0] - self.wrist[0]) * 16 / 9,
                     self.palm[1] - self.wrist[1])
        if span < .004:
            return inf
        return hypot((self.index[0] - self.thumb[0]) * 16 / 9,
                     self.index[1] - self.thumb[1]) / span


@dataclass(frozen=True)
class Person:
    center: Point
    head: Point
    shoulders: tuple[Point, Point]
    hands: tuple[Hand, ...]
    confidence: float = 1
    ident: int = 0
    body: tuple[Point | None, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    time: float
    players: tuple[Person, ...] = ()


def valid(point):
    return all(isfinite(v) and -0.3 <= v <= 1.3 for v in point)


def blend(old, new, alpha):
    return tuple(a + (b - a) * alpha for a, b in zip(old, new))


class Tracker:
    def __init__(self, smoothing=0.65, grace=1.2):
        self.smoothing = smoothing
        self.grace = grace
        self.tracks = {}
        self.next_id = 1

    def update(self, now, observations, *, smooth_hands=True):
        self.tracks = {
            key: entry for key, entry in self.tracks.items() if now - entry[0] <= self.grace
        }
        people = [
            replace(person, hands=tuple(
                replace(hand, raw_pinch=hand.pinch_ratio()) for hand in person.hands
                if hand.confidence >= .55 and all(
                    valid(p) for p in (hand.index, hand.thumb, hand.wrist, hand.palm)
                )
            ))
            for person in observations
            if person.confidence >= .55 and valid(person.center) and valid(person.head)
        ][:2]
        matches = sorted(
            (dist(person.center, old.center), index, key)
            for index, person in enumerate(people)
            for key, (_, old) in self.tracks.items()
        )
        assigned = {}
        used = set()
        for distance, index, key in matches:
            if distance < .30 and index not in assigned and key not in used:
                assigned[index] = key
                used.add(key)
        result = []
        for index, person in enumerate(people):
            key = assigned.get(index)
            if key is None:
                key = self.next_id
                self.next_id += 1
            elif smooth_hands:
                _, old = self.tracks[key]
                previous = {hand.side: hand for hand in old.hands}
                hands = []
                for hand in person.hands:
                    prior = previous.get(hand.side)
                    if prior:
                        hand = replace(hand, **{
                            name: blend(getattr(prior, name), getattr(hand, name), self.smoothing)
                            for name in ("index", "thumb", "wrist", "palm")
                        })
                    hands.append(hand)
                person = replace(person, hands=tuple(hands))
            person = replace(person, ident=key)
            self.tracks[key] = now, person
            result.append(person)
        return Snapshot(now, tuple(sorted(result, key=lambda p: p.ident)))
