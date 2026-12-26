"""Motion games with normalized geometry and deterministic scoring."""
from dataclasses import dataclass
from math import dist, hypot, sin
from random import Random

from .runner import Runner
from .pulse import Pulse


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
    GameType("runner", "Dune Dash", "Raise one hand to jump. Lower it toward your waist to crouch.",
             frozenset({"JUMP", "CROUCH"}), (1,), (255, 185, 96)),
    GameType("pulse", "Pulse Rush", "Reach, duck, and move to the beat.",
             frozenset(), (1,), (89, 234, 255)),
)


def goal_block_distance(point, action):
    """Measure in screen units so horizontal and vertical reach match."""
    scale = 16 / 9
    dx = (point[0] - action.point[0]) * scale
    dy = point[1] - action.point[1]
    if action.end is None:
        return hypot(dx, dy)
    sx = (action.end[0] - action.point[0]) * scale
    sy = action.end[1] - action.point[1]
    length_squared = sx * sx + sy * sy
    if not length_squared:
        return hypot(dx, dy)
    along = max(0, min(1, (dx * sx + dy * sy) / length_squared))
    return hypot(dx - along * sx, dy - along * sy)


@dataclass
class Item:
    x: float
    y: float
    born: float
    owner: int = 0
    radius: float = .055
    velocity: float = 0
    deflected: bool = False
    lateral_velocity: float = 0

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
        self.items, self.effects = [], []
        self.runner = Runner(difficulty, self.random) if game.key == "runner" else None
        self.pulse = Pulse(duration) if game.key == "pulse" else None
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
        x = self.random.uniform(.24, .76)
        balloon_y = self.random.uniform(.29, .72)
        y, velocity = (.12, .43) if key == "goal" else (balloon_y, -.08)
        self.items.append(Item(x, y, now, velocity=velocity))
        self.next_spawn = now + max(.36, 1.26 - .18 * self.difficulty - now * .013)

    def move_football(self, ball, blocks, dt, movement):
        age = self.elapsed - ball.born
        if ball.deflected:
            ball.x += ball.lateral_velocity * dt
            ball.y += ball.velocity * dt
        else:
            ball.y += ball.velocity * dt * movement
            ball.x += sin(age * 3 + ball.born) * dt * .06
            block = min(blocks, key=lambda action: goal_block_distance(ball.point, action),
                        default=None)
            if block is not None and goal_block_distance(ball.point, block) < ball.radius + .035:
                ball.deflected = True
                ball.velocity = -max(.48, ball.velocity * movement * 1.2)
                ball.lateral_velocity = .24 if ball.x >= block.point[0] else -.24
                part = block.body_part or ("Hand" if block.name == "TOUCH" else "Body")
                self.effects.append((ball.point, self.elapsed, f"{part} save!"))
                self.hits[block.player] += 1
                self.scores[block.player] += 10
        horizontal_radius = ball.radius * 9 / 16
        return (-horizontal_radius <= ball.x <= 1 + horizontal_radius
                and -ball.radius <= ball.y <= 1 + ball.radius)

    def update(self, dt, actions, visible):
        if self.done or not set(self.active).issubset(visible):
            return
        if self.countdown > 0:
            self.countdown = max(0, self.countdown - dt)
            return
        self.elapsed += dt
        dt = min(dt, .075)
        key = self.game.key
        if self.runner is not None:
            player = self.active[0]
            self.done = self.runner.update(self.elapsed, dt, {a.name for a in actions
                                                              if a.player == player})
            self.scores[player] = int(self.runner.distance * 100)
            return
        if self.elapsed >= self.duration:
            if key == "goal" and self.turn + 1 < len(self.participants):
                self.turn += 1
                self.items.clear()
                self.effects.clear()
                self.elapsed, self.next_spawn, self.countdown = 0, 0, 3
                self.random.seed(self.seed)
            else:
                self.done = True
            return
        if self.elapsed >= self.next_spawn:
            self.spawn()
        remaining = []
        movement = 1 + .15 * (self.difficulty - 1) + self.elapsed * .008
        blocks = [a for a in actions if a.player in self.active and a.name in {"BODY", "TOUCH"}]
        for item in self.items:
            if key == "goal":
                if self.move_football(item, blocks, dt, movement):
                    remaining.append(item)
                continue
            age = self.elapsed - item.born
            item.y += item.velocity * dt * movement
            item.x += sin(age * 3 + item.born) * dt * .06
            candidates = ((dist(item.point, a.point), a.player) for a in blocks)
            distance, player = min(candidates, default=(1, 0))
            if distance < item.radius + .025:
                self.effects.append((item.point, self.elapsed, ""))
                self.hits[player] += 1
                self.scores[player] += 10
            elif .10 <= item.y <= .94:
                remaining.append(item)
        self.items = remaining
        effect_duration = .85 if key == "goal" else .35
        self.effects = [e for e in self.effects if self.elapsed - e[1] <= effect_duration]
