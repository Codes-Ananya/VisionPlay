"""Five motion games, with normalized geometry and deterministic scoring."""
from dataclasses import dataclass
from math import dist, sin
from random import Random


@dataclass(frozen=True)
class GameType:
    key: str
    title: str
    description: str
    actions: frozenset
    players: tuple
    color: tuple


GAMES = (
    GameType("balloon", "Balloon Pop", "Reach with either hand to pop drifting balloons.",
             frozenset({"TOUCH"}), (1, 2), (255, 105, 139)),
    GameType("goal", "Goalkeeper", "Block incoming footballs with your hands or body.",
             frozenset({"TOUCH", "BODY"}), (1, 2), (145, 228, 146)),
    GameType("dodge", "Dodge Challenge", "Move sideways or duck to avoid obstacles.",
             frozenset({"BODY", "HEAD"}), (1,), (255, 185, 96)),
    GameType("magic", "Magic Hands", "Pinch and release to launch a spell upward.",
             frozenset({"CAST"}), (1,), (194, 155, 255)),
    GameType("reaction", "Reaction Targets", "Touch your targets before they disappear.",
             frozenset({"TOUCH"}), (1, 2), (101, 221, 236)),
)


@dataclass
class Item:
    x: float
    y: float
    born: float
    owner: int = 0
    radius: float = .055
    velocity: float = 0

    @property
    def point(self):
        return self.x, self.y


class Round:
    def __init__(self, game, participants, duration, difficulty, seed):
        self.game, self.participants = game, tuple(participants)
        self.duration, self.difficulty = duration, difficulty
        self.random = Random(seed)
        self.seed = seed
        self.elapsed = 0
        self.scores = dict.fromkeys(participants, 0)
        self.hits = dict.fromkeys(participants, 0)
        self.missed = dict.fromkeys(participants, 0)
        self.reaction = dict.fromkeys(participants, 0.0)
        self.items, self.shots, self.effects = [], [], []
        self.lives = 3
        self.head_baseline = {}
        self.countdown = 3
        self.next_spawn = 0
        self.turn = 0
        self.done = False

    @property
    def active(self):
        if self.game.key == "goal":
            return (self.participants[self.turn],)
        return self.participants

    @property
    def winners(self):
        top = max(self.scores.values())
        return tuple(p for p, score in self.scores.items() if score == top)

    def spawn(self):
        now = self.elapsed
        key = self.game.key
        owners = self.active if key == "reaction" else (0,)
        for owner in owners:
            if owner and len(owners) == 2:
                x = self.random.uniform(.22, .42) + .36 * owners.index(owner)
            else:
                x = self.random.uniform(.24, .76)
            y = {"goal": .12, "dodge": .15, "magic": .27}.get(
                key, self.random.uniform(.29, .72))
            velocity = {"balloon": -.08, "goal": .43, "dodge": .42, "magic": .02}.get(key, 0)
            self.items.append(Item(x, y, now, owner, velocity=velocity))
        self.next_spawn = now + max(.36, 1.26 - .18 * self.difficulty - now * .013)

    def update(self, dt, actions, visible):
        if self.done or not set(self.active).issubset(visible):
            return
        if self.game.key == "dodge":
            for action in actions:
                if action.name == "HEAD":
                    self.head_baseline.setdefault(action.player, action.point[1])
        if self.countdown > 0:
            self.countdown = max(0, self.countdown - dt)
            return
        self.elapsed += dt
        dt = min(dt, .075)
        key = self.game.key
        if self.elapsed >= self.duration:
            if key == "goal" and self.turn + 1 < len(self.participants):
                self.turn += 1
                self.items.clear()
                self.effects.clear()
                self.elapsed, self.next_spawn, self.countdown = 0, 0, 3
                self.random.seed(self.seed)
            else:
                self.done = True
                if key == "reaction":
                    for item in self.items:
                        self.missed[item.owner] += 1
            return
        if self.elapsed >= self.next_spawn:
            self.spawn()
        for action in actions:
            if action.name == "CAST":
                self.shots.append(Item(*action.point, self.elapsed, action.player, .025, -.85))
        for shot in self.shots:
            shot.y += shot.velocity * dt
        self.shots = [s for s in self.shots if s.y > -.05]
        remaining = []
        movement = 1 + .15 * (self.difficulty - 1) + self.elapsed * .008
        for item in self.items:
            age = self.elapsed - item.born
            item.y += item.velocity * dt * movement
            if key in {"balloon", "goal", "magic"}:
                item.x += sin(age * 3 + item.born) * dt * .06
            if key == "goal" and item.y < .39:
                remaining.append(item)
                continue
            if key == "dodge" and item.y < .69:
                remaining.append(item)
                continue
            names = {"dodge": {"HEAD"}, "goal": {"BODY", "TOUCH"}}.get(key, {"TOUCH"})
            candidates = ([(dist(item.point, s.point), s.owner, s) for s in self.shots]
                          if key == "magic" else [
                              (abs(item.x - a.point[0]) if key == "dodge" else dist(item.point, a.point),
                               a.player, None)
                              for a in actions if a.name in names
                              and a.player in self.active and (not item.owner or a.player == item.owner)
                              and (key != "dodge"
                                   or a.point[1] < self.head_baseline[a.player] + .10)
                          ])
            distance, player, shot = min(candidates, default=(1, 0, None),
                                         key=lambda c: c[:2])
            if distance < item.radius + .025:
                self.effects.append((item.point, self.elapsed))
                if key == "dodge":
                    self.lives -= 1
                    self.done = self.lives <= 0
                    if self.done:
                        break
                else:
                    self.hits[player] += 1
                    self.reaction[player] += age
                    self.scores[player] += max(1, 10 - int(age * 3)) if key == "reaction" else 10
                if shot is not None:
                    self.shots.remove(shot)
            elif key == "dodge" or item.y > .94 or (key == "balloon" and item.y < .10) or (key in {"reaction", "magic"}
                                                  and age > 2.9 - .35 * self.difficulty):
                if key == "dodge":
                    self.scores[self.active[0]] += 10
                elif item.owner:
                    self.missed[item.owner] += 1
            else:
                remaining.append(item)
        self.items = remaining
        self.effects = [e for e in self.effects if self.elapsed - e[1] <= .35]
