"""Pulse Rush movement recognition and beat scheduling."""
from collections import Counter, deque
from dataclasses import dataclass
from math import dist

# MediaPipe pose indices. Left/right are displayed in screen space.
JOINTS = (0, 11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28, 31, 32)
EXERCISES = {
    "left_bend": "Left arm bends", "right_bend": "Right arm bends",
    "extend": "Both-arm extensions", "squat": "Squats",
    "left_knee": "Left knee raises", "right_knee": "Right knee raises",
}
CUES = {
    "left": "Reach left", "right": "Reach right", "reward": "Hands up",
    "double_reward": "Both hands up",
    "duck": "Duck under the beam", "jump": "Jump over the floor pulse",
    "left_bend": "Bend your left arm", "right_bend": "Bend your right arm",
    "extend": "Extend both arms", "squat": "Squat and stand",
    "left_knee": "Lift your left knee", "right_knee": "Lift your right knee",
}
PATTERNS = (
    (("left",), ("right",), ("left",), ("right",)),
    (("left",), ("right",), ("reward",), ("duck",), ("jump",)),
    (("left_bend",), ("right_bend",), ("extend",), ("squat",),
     ("left_knee",), ("right_knee",), ("duck",), ("jump",)),
    (("left", "right"), ("double_reward",), ("left_knee",), ("extend",),
     ("duck",), ("jump",), ("right_bend",), ("squat",)),
)
STAGES = ("Warm-up", "Build", "Rhythm", "High Energy")
INTENSITIES = ("Warm-up", "Moderate", "Active", "High Energy")
SIDES = ((11, 13, 15, 23, 25, 27, 31), (12, 14, 16, 24, 26, 28, 32))


def full_body(player):
    return player is not None and all(
        index < len(player.body) and player.body[index] is not None for index in JOINTS
    )


def joint_angle(a, b, c):
    a, b, c = ((p[0] * 16 / 9, p[1]) for p in (a, b, c))
    ab, bc = dist(a, b), dist(b, c)
    if min(ab, bc) < .006:
        return 1
    # Cosine of the interior angle. Straight limbs approach -1.
    return max(-1, min(1, (ab * ab + bc * bc - dist(a, c) ** 2) / (2 * ab * bc)))


@dataclass
class Target:
    kind: str
    due: float
    approach: float
    window: float
    hit: bool = False

    def progress(self, time):
        return (time - self.due + self.approach) / self.approach


class Pulse:
    BEAT = .5
    CALIBRATION = .65
    LOSS_GRACE = .14

    def __init__(self, duration, low_impact=False):
        self.duration = duration
        self.low_impact = low_impact
        self.elapsed = self.total = self.active_time = 0.0
        self.calibration = []
        self.baseline = None
        self.body = {}
        self.hands = ()
        self.trail = deque(maxlen=5)
        self.last_frame = self.last_visible = None
        self.tracking_valid = False
        self.reacquired = True
        self.resume_blocked = set()
        self.visible = False
        self.countdown = 3.0
        self.next_beat = 4
        self.beat = -1
        self.stage = self.pattern_index = 0
        self.recent = deque(maxlen=8)
        self.targets = []
        self.effects = deque(maxlen=24)
        self.sounds = deque(maxlen=20)
        self.score = self.combo = self.best_combo = 0
        self.coins = self.rewards = self.crouches = self.jumps = 0
        self.attempts = self.avoided = self.exercise_cues = self.exercise_hits = 0
        self.timing_total = self.timing_count = 0
        self.rhythm_streak = self.best_rhythm = 0
        self.boost_ends = 0
        self.reps = Counter(dict.fromkeys(EXERCISES, 0))
        self.excursions = {}
        self.cooldown = {}
        self.motion_times = deque()
        self.active_signals = set()
        self.flight = False
        self.jump_rest_time = None
        self.intensity = 0
        self.timeline = []
        self.last_timeline_second = -1
        self.energy = 100
        self.done = False

    @property
    def calibrated(self):
        return self.baseline is not None

    def interrupt(self):
        self.excursions.clear()
        self.active_signals.clear()
        self.motion_times.clear()
        self.flight = False
        self.jump_rest_time = None
        self.last_visible = None
        self.tracking_valid = False
        self.reacquired = True
        self.visible = False
        self.body.clear()
        self.hands = ()
        self.trail.clear()

    def sample(self, stamp, player):
        if stamp == self.last_frame:
            return None, ()
        self.last_frame = stamp
        if not full_body(player):
            self.tracking_valid = False
            self.reacquired = True
            if not self.calibrated:
                self.calibration.clear()
            self.excursions.clear()
            self.active_signals.clear()
            self.motion_times.clear()
            self.flight = False
            self.jump_rest_time = None
            return None, ()
        fresh = {index: player.body[index] for index in JOINTS}
        if self.last_visible is not None and stamp - self.last_visible > self.LOSS_GRACE:
            self.interrupt()
            if not self.calibrated:
                self.calibration.clear()
        self.last_visible = stamp
        self.tracking_valid = True
        self.trail.append(dict(self.body))
        for key, point in fresh.items():
            old = self.body.get(key, point)
            self.body[key] = tuple(.72 * b + .28 * a for a, b in zip(old, point))
        self.hands = player.hands
        if not self.calibrated:
            if self.calibration and max(dist(fresh[k], self.calibration[0][1][k])
                                        for k in (0, 11, 12, 23, 24, 27, 28)) > .045:
                self.calibration.clear()
            self.calibration.append((stamp, fresh))
            if stamp - self.calibration[0][0] >= self.CALIBRATION and len(self.calibration) >= 4:
                self.baseline = {
                    k: tuple(sum(row[k][axis] for _, row in self.calibration) /
                             len(self.calibration) for axis in (0, 1)) for k in JOINTS
                }
                self.calibration.clear()
            return None, ()
        return self.recognize(fresh)

    def recognize(self, fresh):
        body, base = self.body, self.baseline
        span = max(.12, abs(base[23][1] + base[24][1] - base[11][1] - base[12][1]) / 2)
        hip = (body[23][1] + body[24][1]) / 2
        hips_drop = hip - (base[23][1] + base[24][1]) / 2
        feet_rise = min(base[k][1] - body[k][1] for k in (27, 28))
        knees = [joint_angle(body[h], body[k], body[a]) for _, _, _, h, k, a, _ in SIDES]
        duck = hips_drop > .22 * span and body[0][1] - base[0][1] > .20 * span and max(knees) > -.91
        if self.low_impact:
            heel_rise = min(base[a][1] - body[a][1] for a in (27, 28))
            toe_shift = max(abs(base[t][1] - body[t][1]) for t in (31, 32))
            jump = heel_rise > .10 * span and toe_shift < .10 * span and hips_drop < .06 * span
        else:
            if hips_drop > -.07 * span and feet_rise < .08 * span:
                self.jump_rest_time = self.elapsed
                self.flight = False
            elif (self.jump_rest_time is not None
                  and self.elapsed - self.jump_rest_time < .50
                  and hips_drop < -.17 * span and feet_rise > .17 * span):
                self.flight = True
            jump = self.flight and hips_drop < -.12 * span and feet_rise > .12 * span
        signals = {"duck": duck, "jump": jump}
        cycle = {}
        extensions = []
        for group, direction in zip(sorted(SIDES, key=lambda s: base[s[0]][0]), (-1, 1)):
            shoulder, elbow, wrist, hip_index, knee, ankle, _ = group
            side = "left" if direction < 0 else "right"
            # Use fresh wrist positions for immediate reaches.
            hand_x, hand_y = fresh[wrist]
            detected = min(self.hands, key=lambda h: dist(h.wrist, fresh[wrist]), default=None)
            if detected and dist(detected.wrist, fresh[wrist]) < .045:
                hand_x, hand_y = detected.palm
            facing_out = direction * (hand_x - fresh[shoulder][0]) > .50 * span
            signals[side] = facing_out and abs(hand_y - fresh[shoulder][1]) < .85 * span
            signals[side + "_high"] = hand_y < fresh[shoulder][1] - .26 * span
            elbow_angle = joint_angle(body[shoulder], body[elbow], body[wrist])
            cycle[side + "_bend"] = (elbow_angle > -.20, elbow_angle < -.72)
            cycle[side + "_knee"] = (
                base[knee][1] - body[knee][1] > .27 * span
                and body[hip_index][1] > body[knee][1] - .25 * span
                and base[ankle][1] - body[ankle][1] > .14 * span,
                abs(base[knee][1] - body[knee][1]) < .11 * span,
            )
            extensions.append(signals[side] and elbow_angle < -.78)
        signals["reward"] = signals["left_high"] or signals["right_high"]
        signals["double_reward"] = signals["left_high"] and signals["right_high"]
        if self.reacquired:
            self.resume_blocked = {kind for kind, active in signals.items() if active}
            self.reacquired = False
            # Start exercise cycles from rest after a tracking interruption.
            self.cooldown.update((name, float("inf")) for name, (active, _) in cycle.items() if active)
        self.resume_blocked.intersection_update(kind for kind, active in signals.items() if active)
        for kind in self.resume_blocked:
            signals[kind] = False
        cycle["extend"] = (all(extensions), not any(extensions))
        cycle["squat"] = (duck, hips_drop < .09 * span and max(knees) < -.78)
        completed = []
        for name, (engaged, released) in cycle.items():
            if released and self.cooldown.get(name) == float("inf"):
                self.cooldown.pop(name)
            if engaged and self.elapsed >= self.cooldown.get(name, 0):
                self.excursions.setdefault(name, self.elapsed)
            elif released and name in self.excursions:
                start = self.excursions.pop(name)
                if .12 <= self.elapsed - start <= 2.5:
                    self.reps[name] += 1
                    completed.append(name)
                    self.cooldown[name] = self.elapsed + .20
        return signals, completed

    def update(self, stamp, player, dt):
        self.total += dt
        signals, completed = self.sample(stamp, player)
        self.visible = self.tracking_valid and self.last_visible is not None and (
            stamp - self.last_visible <= self.LOSS_GRACE)
        if not self.visible or not self.calibrated:
            return
        if self.countdown > 0:
            self.countdown = max(0, self.countdown - dt)
            self.excursions.clear()
            self.reps = Counter(dict.fromkeys(EXERCISES, 0))
            return
        self.elapsed += dt
        self.schedule()
        if signals is not None:
            self.resolve(signals, completed)
        self.track_activity(dt, signals, completed)
        self.done = self.elapsed >= self.duration or self.energy <= 0

    def schedule(self):
        beat = int(self.elapsed / self.BEAT)
        if beat != self.beat:
            self.beat = beat
            self.sounds.append("beat")
        if self.next_beat * self.BEAT - 1.6 > self.elapsed:
            return
        pattern = PATTERNS[self.stage]
        group = pattern[self.pattern_index % len(pattern)]
        self.pattern_index += 1
        due = self.next_beat * self.BEAT
        window = (.42, .35, .30, .24)[self.stage]
        self.targets.extend(Target(kind, due, 1.6, window) for kind in group)
        self.next_beat += (4, 4, 4, 3)[self.stage]
        if any(kind in ("duck", "jump") for kind in group):
            self.sounds.append("warning")

    def resolve(self, signals, completed):
        for target in self.targets:
            if target.hit:
                continue
            delta = self.elapsed - target.due
            movement = target.kind in completed if target.kind in EXERCISES else signals[target.kind]
            # A dodge has to persist until the obstacle arrives. Touches and
            # completed exercises can land anywhere inside their beat window.
            earliest = 0 if target.kind in ("duck", "jump") else -target.window
            if movement and earliest <= delta <= target.window:
                self.record(target.kind, delta, target.window)
                target.hit = True
            elif delta > target.window:
                self.record(target.kind, None, target.window)
                target.hit = True
        self.targets = [target for target in self.targets if self.elapsed < target.due + .48]

    def record(self, kind, delta, window):
        hazard = kind in ("duck", "jump")
        exercise = kind in EXERCISES
        success = delta is not None
        if hazard:
            self.attempts += 1
        if exercise:
            self.exercise_cues += 1
        self.timing_count += 1
        self.recent.append(success)
        if success:
            self.combo += 1
            self.best_combo = max(self.best_combo, self.combo)
            self.timing_total += 1 - abs(delta) / window
            self.rhythm_streak = self.rhythm_streak + 1 if abs(delta) < .10 else 0
            self.best_rhythm = max(self.best_rhythm, self.rhythm_streak)
            self.coins += kind in ("left", "right")
            reward = kind in ("reward", "double_reward")
            self.rewards += reward
            self.avoided += hazard
            self.crouches += kind == "duck"
            self.jumps += kind == "jump"
            self.exercise_hits += exercise
            points = 40 if kind == "double_reward" else 30 if reward else 20 if exercise or hazard else 10
            points *= self.multiplier
            points += 5 if abs(delta) < .10 else 0
            if reward:
                self.boost_ends = self.elapsed + 4
            self.score += points
            self.effects.append((self.elapsed, kind, f"+{points}"))
            self.sounds.append(kind if hazard else "reward" if reward else
                               "exercise" if exercise else "coin")
            if self.combo % 5 == 0:
                self.sounds.append("combo")
        else:
            self.combo = 0
            self.rhythm_streak = 0
            if hazard:
                self.energy = max(0, self.energy - 12)
                self.effects.append((self.elapsed, kind, "Impact"))
                self.sounds.append("impact")
        if len(self.recent) >= 6:
            successes = sum(self.recent)
            if successes == len(self.recent) and self.stage < 3:
                self.stage += 1
                self.score += 50
                self.pattern_index = 0
                self.recent.clear()
                self.sounds.append("stage")
            elif successes <= 2 and self.stage:
                self.stage -= 1
                self.pattern_index = 0
                self.recent.clear()

    def track_activity(self, dt, signals, completed):
        if signals is not None:
            now_active = {key for key in ("left", "right", "reward", "duck", "jump")
                          if signals[key]}
            self.motion_times.extend(self.elapsed for _ in (now_active - self.active_signals))
            self.motion_times.extend(self.elapsed for _ in completed)
            self.active_signals = now_active
        while self.motion_times and self.elapsed - self.motion_times[0] > 4:
            self.motion_times.popleft()
        moving = bool(self.motion_times and self.elapsed - self.motion_times[-1] <= 1.15)
        self.active_time += dt if moving else 0
        self.intensity = min(3, len(self.motion_times) // 2) if moving else 0
        second = int(self.total)
        if second != self.last_timeline_second:
            self.last_timeline_second = second
            self.timeline.append((second, self.intensity))

    def summary(self):
        badges = []
        conditions = (
            (self.coins >= 50, "First 50 Coins"),
            (self.attempts >= 4 and self.avoided == self.attempts, "Perfect Dodge"),
            (self.reps["squat"] >= 20, "20 Squats"),
            (sum(self.reps[name] for name in ("left_bend", "right_bend", "extend")) >= 12,
             "Arm Power"),
            (self.best_combo >= 12, "No Miss Streak"),
            (sum(level == 3 for _, level in self.timeline) >= 8, "High Energy Champion"),
            (self.active_time >= 20 and self.active_time >= .65 * self.elapsed, "Consistency Master"),
        )
        badges.extend(title for earned, title in conditions if earned)
        return dict(total=round(self.total, 1), active=round(self.active_time, 1),
                    score=self.score, combo=self.best_combo, coins=self.coins, rewards=self.rewards,
                    crouches=self.crouches, jumps=self.jumps, attempts=self.attempts,
                    avoided=self.avoided, exercise_hits=self.exercise_hits,
                    exercise_cues=self.exercise_cues,
                    beats=self.timing_count,
                    accuracy=round(100 * self.timing_total / max(1, self.timing_count)),
                    reps=dict(self.reps), timeline=list(self.timeline), badges=badges,
                    best_rhythm=self.best_rhythm)

    @property
    def multiplier(self):
        return min(4, 1 + self.combo // 5) * (2 if self.elapsed < self.boost_ends else 1)
