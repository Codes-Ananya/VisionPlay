"""Gesture-controlled desert runner physics in normalized screen coordinates."""
from dataclasses import dataclass

from .gestures import RunnerHandGuide


@dataclass
class Obstacle:
    x: float
    kind: str

    @property
    def bounds(self):
        if self.kind == "cactus":
            return self.x - .024, self.x + .024, 0, .105
        return self.x - .040, self.x + .040, .105, .195


class Runner:
    X = .20
    GROUND = .81
    HALF_WIDTH = .025
    JUMP_SPEED = 1.20
    GRAVITY = 3.8
    CROUCH_SECONDS = .60

    def __init__(self, difficulty, random):
        self.difficulty = difficulty
        self.random = random
        self.height = self.velocity = self.distance = 0.0
        self.crouching = self.jump_held = False
        self.crouch_held = False
        self.crouch_remaining = 0.0
        self.finished_gesture = None
        self.jump_buffer = 0.0
        self.hand_guide: RunnerHandGuide | None = None
        self.obstacles = []
        self.next_spawn = .20
        self.next_kind = "cactus"
        self.speed = self.speed_at(0)

    def speed_at(self, elapsed):
        return min(.84, .38 + .045 * (self.difficulty - 1) + .009 * elapsed)

    @property
    def body_height(self):
        return .065 if self.crouching else .15

    def update(self, elapsed, dt, actions):
        self.finished_gesture = None
        jump = "JUMP" in actions
        crouch = "CROUCH" in actions
        if jump and not self.jump_held:
            self.jump_buffer = .12
        self.jump_held = jump
        if crouch:
            self.jump_buffer = 0
        if self.jump_buffer > 0 and self.height == 0:
            self.velocity = self.JUMP_SPEED
            self.jump_buffer = 0
        self.jump_buffer = max(0, self.jump_buffer - dt)
        if self.height > 0 or self.velocity > 0:
            self.height = max(0, self.height + self.velocity * dt - .5 * self.GRAVITY * dt * dt)
            self.velocity = self.velocity - self.GRAVITY * dt if self.height > 0 else 0
            if self.height == 0:
                self.finished_gesture = "JUMP"
        if crouch and not self.crouch_held:
            self.crouch_remaining = self.CROUCH_SECONDS
        self.crouch_held = crouch
        self.crouching = crouch and self.crouch_remaining > 0
        if self.crouching:
            self.crouch_remaining = max(0, self.crouch_remaining - dt)
            if self.crouch_remaining == 0:
                self.finished_gesture = "CROUCH"

        self.speed = self.speed_at(elapsed)
        self.distance += self.speed * dt
        if elapsed >= self.next_spawn:
            self.obstacles.append(Obstacle(1.045, self.next_kind))
            self.next_kind = "flyer" if self.next_kind == "cactus" else "cactus"
            self.next_spawn = elapsed + max(1.02, 1.65 - .012 * elapsed)
            self.next_spawn += self.random.uniform(0, .32)
        for obstacle in self.obstacles:
            obstacle.x -= self.speed * dt
        self.obstacles = [obstacle for obstacle in self.obstacles if obstacle.bounds[1] >= 0]

        bottom, top = self.height, self.height + self.body_height
        for obstacle in self.obstacles:
            left, right, low, high = obstacle.bounds
            if (left < self.X + self.HALF_WIDTH and right > self.X - self.HALF_WIDTH
                    and low < top and high > bottom):
                return True
        return False
