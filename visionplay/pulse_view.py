"""Pulse Rush presentation and event audio."""
from array import array
from functools import lru_cache
from math import exp, pi, sin, cos
from pathlib import Path

import pygame as pg

from .pulse import CUES, EXERCISES, INTENSITIES, SIDES, STAGES, full_body

W, H = 1280, 720
CAMERA_BOX = (256, 155, 768, 432)
INK, MUTED = (240, 247, 255), (161, 184, 210)
CYAN, BLUE, PINK, GOLD = (82, 236, 255), (112, 135, 254), (247, 99, 191), (255, 208, 107)
NAVY, PANEL = (9, 14, 30), (17, 27, 52)
COLORS = (BLUE, CYAN, GOLD, PINK)
BONES = [(11, 12), (23, 24)] + [
    (a, b) for s, e, w, h, k, n, f in SIDES
    for a, b in ((0, s), (s, e), (e, w), (s, h), (h, k), (k, n), (n, f))
]
PALETTE = {"left": GOLD, "right": GOLD, "reward": GOLD, "double_reward": GOLD,
           "duck": PINK, "jump": BLUE}
SOUNDS = {
    "beat": (115, 62, .10), "coin": (820, 1420, .15), "reward": (440, 1480, .35),
    "duck": (360, 115, .22), "jump": (290, 780, .22), "impact": (170, 52, .28),
    "warning": (460, 510, .17), "exercise": (520, 730, .13),
    "combo": (650, 1320, .27), "stage": (340, 1180, .42),
}


def box(canvas, rect, fill=PANEL, outline=None):
    pg.draw.rect(canvas, fill, rect, border_radius=16)
    if outline:
        pg.draw.rect(canvas, outline, rect, 1, border_radius=16)


@lru_cache(maxsize=1)
def gradient():
    surface = pg.Surface((W, H))
    for y in range(H):
        t = 1 - min(1, abs(y - 355) / 385)
        pg.draw.line(surface, (8 + round(20 * t), 12 + round(12 * t),
                               27 + round(43 * t)), (0, y), (W, y))
    return surface


def position(point):
    x, y, w, h = CAMERA_BOX
    return x + round(point[0] * w), y + round(point[1] * h)


def cue_text(kind, pulse):
    return "Rise onto your toes" if kind == "jump" and pulse.low_impact else CUES[kind]


def target_position(kind, pulse):
    if pulse.baseline and kind in ("left", "right"):
        base = pulse.baseline
        left, right = sorted((base[11], base[12]))
        reach = abs(base[23][1] + base[24][1] - left[1] - right[1]) * .34
        x, y = (left[0] - reach, left[1]) if kind == "left" else (right[0] + reach, right[1])
        return position((max(.22, min(.78, x)), max(.24, min(.69, y))))
    return {"left": (330, 355), "right": (950, 355), "reward": (640, 188), "double_reward": (640, 188),
            "duck": (640, 290), "jump": (640, 584)}.get(kind, (640, 330))


class PulseView:
    def __init__(self):
        self.overlay = pg.Surface((W, H), pg.SRCALPHA)
        self.sfx = {}
        self.music = self.channel = None
        self.music_running = False
        self.session = None
        mixer = pg.mixer.get_init()
        if mixer and mixer[1] == -16:
            rate, _, channels = mixer
            for name, (start, end, length) in SOUNDS.items():
                samples = array("h")
                for i in range(int(rate * length)):
                    t = i / rate
                    phase = 2 * pi * (start * t + (end - start) * t * t / (2 * length))
                    wave = sin(phase) + .20 * sin(phase * 2)
                    value = int(4800 * min(1, i / 120) * exp(-4 * t / length) * wave)
                    samples.extend([value] * channels)
                self.sfx[name] = pg.mixer.Sound(buffer=samples.tobytes())
            backing = Path(__file__).with_name("assets") / "pulse-rush.wav"
            if backing.is_file():
                self.music = pg.mixer.Sound(str(backing))
                pg.mixer.set_reserved(1)
                self.channel = pg.mixer.Channel(0)

    def audio(self, console):
        pulse = console.round.pulse if console.round else None
        if self.session != console.session:
            self.session = console.session
            if self.channel:
                self.channel.stop()
            self.music_running = False
        playing = bool(console.scene == "game" and pulse and pulse.visible
                       and pulse.calibrated and pulse.countdown == 0)
        if not playing:
            if self.music_running:
                self.channel.pause()
            self.music_running = False
            if pulse:
                pulse.sounds.clear()
            return
        level = console.pulse_volume / 100
        if self.music:
            self.channel.set_volume(.50 * level)
            if not self.music_running:
                if self.channel.get_busy():
                    self.channel.unpause()
                else:
                    self.channel.play(self.music, loops=-1)
            self.music_running = True
        for name in pulse.sounds:
            sound = self.sfx.get(name)
            if sound and level:
                sound.set_volume(level if name != "beat" else .35 * level)
                sound.play()
        pulse.sounds.clear()

    def draw(self, view, console, preview):
        canvas = view.canvas
        pulse = console.round.pulse
        canvas.blit(gradient(), (0, 75), (0, 75, W, H - 75))
        if preview is not None:
            preview.set_alpha(191)
            canvas.blit(preview, CAMERA_BOX[:2])
            preview.set_alpha(None)
            pg.draw.rect(canvas, (61, 87, 126), CAMERA_BOX, 1, border_radius=3)
        layer = self.overlay
        layer.fill((0, 0, 0, 0))
        phase = (pulse.elapsed / pulse.BEAT) % 1
        for radius in range(70, 12, -7):
            alpha = round((1 - radius / 77) ** 2 * (35 - 16 * phase))
            pg.draw.circle(layer, (*PINK, alpha), (640, 302), radius)
        for x in (-480, -120, 210, 440, 840, 1070, 1400, 1760):
            pg.draw.line(layer, (*BLUE, 58), (640, 300), (x, 716), 2)
        for i in range(10):
            z = ((i + phase) / 10) ** 2
            width, height = round(45 + 1420 * z), round(19 + 710 * z)
            rect = pg.Rect(0, 0, width, height)
            rect.center = (640, 302 + round(105 * z))
            pg.draw.rect(layer, (105, 125, 250, 36 + round(46 * z)), rect, 2, border_radius=22)
            for side in (-1, 1):
                x = 640 + side * (width // 2 - 7)
                y = rect.bottom - height // 4
                pg.draw.circle(layer, (*CYAN, 50 + round(130 * (1 - phase))), (x, y),
                               2 + round(z * 4))
        if pulse.visible:
            for i, points in enumerate(pulse.trail):
                for a, b in BONES:
                    if a in points and b in points:
                        pg.draw.line(layer, (*CYAN, 15 + 5 * i), position(points[a]),
                                     position(points[b]), 3)
            for a, b in BONES:
                if a in pulse.body and b in pulse.body:
                    pg.draw.line(layer, (*CYAN, 55), position(pulse.body[a]),
                                 position(pulse.body[b]), 13)
                    pg.draw.line(layer, (*CYAN, 225), position(pulse.body[a]),
                                 position(pulse.body[b]), 3)
            for index, point in pulse.body.items():
                pg.draw.circle(layer, (*INK, 245), position(point), 5 if index != 0 else 10)
            for hand in pulse.hands:
                pg.draw.lines(layer, (*GOLD, 220), False,
                              [position(p) for p in (hand.index, hand.palm, hand.thumb)], 2)
        canvas.blit(layer, (0, 0))
        for kind in ("left", "right"):
            pg.draw.circle(canvas, (100, 94, 126), target_position(kind, pulse), 47, 2)
        for target in reversed(pulse.targets):
            if target.hit and target.kind not in ("duck", "jump"):
                continue
            depth = max(0, min(1.22, target.progress(pulse.elapsed)))
            end_x, end_y = target_position(target.kind, pulse)
            x = round(640 + (end_x - 640) * depth)
            y = round(290 + (end_y - 290) * depth)
            size = 6 + round(34 * depth)
            self.shape(canvas, target.kind, x, y, size, phase)
        for born, kind, label in pulse.effects:
            age = pulse.elapsed - born
            if age > .65:
                continue
            x, y = target_position(kind, pulse)
            color = PINK if label == "Impact" else GOLD
            radius = round(25 + 92 * age)
            pg.draw.circle(canvas, color, (x, y), radius, 2)
            for i in range(8):
                angle = i * pi / 4 + age
                pg.draw.circle(canvas, color, (x + round(radius * cos(angle)),
                                               y + round(radius * sin(angle))), 2)
            view.text(label, x, y - 54 - round(age * 20), 25, color, True, True)
        self.hud(view, pulse)
        if not pulse.visible or not pulse.calibrated or pulse.countdown > 0:
            box(canvas, (356, 252, 568, 139), NAVY, CYAN)
            title = ("Step back until your shoes are visible" if not pulse.visible
                     else "Stand comfortably still" if not pulse.calibrated
                     else str(max(1, int(pulse.countdown + .99))))
            detail = ("Keep your head, hands and feet in frame" if not pulse.visible
                      else "Calibrating your resting pose" if not pulse.calibrated
                      else "Reach as the targets arrive")
            view.text(title, 640, 275, 32, INK, True, True)
            view.text(detail, 640, 333, 19, MUTED, True)
        else:
            pending = [t for t in pulse.targets if not t.hit]
            if pending:
                first = min(t.due for t in pending)
                prompt = "  +  ".join(cue_text(t.kind, pulse) for t in pending if t.due == first)
                box(canvas, (344, 638, 592, 51), NAVY, (73, 101, 155))
                view.text(prompt, 640, 651, 23, INK, True, True)

    @staticmethod
    def shape(canvas, kind, x, y, size, phase):
        color = PALETTE.get(kind, CYAN)
        if kind in ("left", "right"):
            width = max(8, round(size * (1.15 + .45 * abs(cos(phase * pi)))))
            shape = pg.Rect(0, 0, width, size * 2)
            shape.center = (x, y)
            pg.draw.ellipse(canvas, (109, 64, 45), shape.move(4, 3))
            pg.draw.ellipse(canvas, GOLD, shape)
            pg.draw.ellipse(canvas, (159, 95, 50), shape.inflate(-width * .28, -size * .39), 2)
        elif kind == "duck":
            box(canvas, (x - size * 6, y - size // 3, size * 12, size * 2 // 3), PINK)
            pg.draw.line(canvas, INK, (x - size * 5, y), (x + size * 5, y), 2)
        elif kind == "jump":
            pg.draw.polygon(canvas, BLUE, [(x - size * 5, y + size // 2), (x + size * 5, y + size // 2),
                                           (x + size * 3, y - size), (x - size * 3, y - size)])
            pg.draw.lines(canvas, INK, False, [(x - size, y), (x, y - size // 2), (x + size, y)], 3)
        elif kind in ("reward", "double_reward"):
            vertices = []
            for i in range(12):
                radius = size if i % 2 == 0 else size * .48
                angle = i * pi / 6 - pi / 2
                vertices.append((x + radius * cos(angle), y + radius * sin(angle)))
            pg.draw.polygon(canvas, GOLD, vertices)
            pg.draw.polygon(canvas, INK, vertices, 2)
            if kind == "double_reward":
                pg.draw.circle(canvas, GOLD, (x, y), size + 8, 2)
        else:
            vertices = [(x + size * cos(i * pi / 3), y + size * sin(i * pi / 3)) for i in range(6)]
            pg.draw.polygon(canvas, color, vertices)
            pg.draw.polygon(canvas, INK, vertices, 2)
            pg.draw.circle(canvas, NAVY, (x, y), max(4, size // 2))

    def hud(self, view, pulse):
        canvas = view.canvas
        box(canvas, (34, 99, 218, 224), NAVY, (58, 103, 150))
        view.text("PULSE RUSH", 52, 112, 22, CYAN, bold=True)
        view.text(f"{pulse.score:,}", 52, 147, 42, INK, bold=True)
        view.text(f"{STAGES[pulse.stage]}  ·  ×{pulse.multiplier}", 54, 205, 19, GOLD)
        view.text(f"Combo {pulse.combo}  ·  Best {pulse.best_combo}", 54, 236, 17, MUTED)
        pg.draw.rect(canvas, PANEL, (54, 280, 174, 10), border_radius=4)
        pg.draw.rect(canvas, PINK, (54, 280, round(174 * pulse.energy / 100), 10), border_radius=4)
        view.text(f"Energy {pulse.energy}%", 54, 295, 14, MUTED)
        box(canvas, (1032, 99, 214, 284), NAVY, (58, 103, 150))
        view.text(INTENSITIES[pulse.intensity], 1050, 112, 21, COLORS[pulse.intensity], bold=True)
        view.text(f"Active {pulse.active_time:.1f}s  /  {pulse.total:.0f}s", 1050, 145, 17, INK)
        view.text(f"Dodges {pulse.avoided}   ↑ {pulse.jumps}   ↓ {pulse.crouches}", 1050, 174, 17, INK)
        for i, (key, title) in enumerate(EXERCISES.items()):
            view.text(title, 1050, 216 + i * 23, 14, MUTED)
            view.text(str(pulse.reps[key]), 1223, 216 + i * 23, 15, CYAN, True, True)

    def lobby(self, view, console):
        visible = any(full_body(p) for p in console.snapshot.players) if console.snapshot else False
        box(view.canvas, (295, 106, 690, 214), NAVY, CYAN)
        view.text("Pulse Rush", 640, 125, 49, INK, True, True)
        view.text("Clear the area around you. Keep your head and shoes in frame.",
                  640, 197, 22, MUTED, True)
        view.text("Full body in frame. Raise a hand to begin." if visible
                  else "Step back until your whole body is visible.", 640, 242, 24,
                  CYAN if visible else GOLD, True, True)
        view.text("Reach for coins and move as the targets reach their markers.", 640, 278, 18, MUTED, True)

    def dashboard(self, view, console):
        if console.scene == "fitness_clear":
            view.text("Clear your Pulse Rush sessions and personal best?", 640, 217,
                      31, INK, True, True)
            return
        if console.scene == "fitness_history":
            self.history(view, console)
            return
        summary = console.round.pulse.summary()
        self.dashboard_header(view, "Session complete", "Pulse Rush")
        cards = (("Score", f"{summary['score']:,}"), ("Session", f"{summary['total']:.1f}s"),
                 ("Active", f"{summary['active']:.1f}s"), ("Best combo", summary["combo"]),
                 ("Coins", summary["coins"]), ("Rewards", summary["rewards"]))
        for i, (label, value) in enumerate(cards):
            x = 55 + 196 * i
            box(view.canvas, (x, 191, 182, 82), PANEL)
            view.text(str(value), x + 16, 200, 29, CYAN, bold=True)
            view.text(label, x + 16, 240, 16, MUTED)
        box(view.canvas, (55, 294, 385, 310))
        view.text("Movement", 75, 310, 24, INK, bold=True)
        rows = [(title, summary["reps"][key]) for key, title in EXERCISES.items()]
        rows.extend([("Successful crouches", summary["crouches"]), ("Successful jumps", summary["jumps"])])
        for i, (label, value) in enumerate(rows):
            view.text(label, 78, 353 + i * 27, 17, MUTED)
            view.text(str(value), 413, 353 + i * 27, 17, INK, True, True)
        box(view.canvas, (454, 294, 771, 310))
        view.text("Performance", 475, 309, 24, INK, bold=True)
        avoidance = 100 * summary["avoided"] / max(1, summary["attempts"])
        exercise = 100 * summary["exercise_hits"] / max(1, summary["exercise_cues"])
        def rate(value, count):
            return f"{value:.0f}%" if count else "N/A"
        view.text(f"Dodges {summary['avoided']}/{summary['attempts']} ({rate(avoidance, summary['attempts'])})"
                  f"   ·   Rhythm {rate(summary['accuracy'], summary['beats'])}"
                  f"   ·   Exercises {rate(exercise, summary['exercise_cues'])}",
                  475, 354, 18, CYAN)
        view.text("Activity over time", 475, 400, 18, INK, bold=True)
        self.timeline(view, summary)
        badges = summary["badges"]
        if badges:
            x, y = 478, 526
            for badge in badges:
                width = view.text_image(badge, 14, GOLD, True).get_width() + 22
                if x + width > 1190:
                    x, y = 478, 553
                glow = max(0, 1 - console.results_elapsed / 1.2)
                color = tuple(round(channel + (255 - channel) * glow) for channel in GOLD)
                box(view.canvas, (x, y, width, 24), NAVY, color)
                view.text(badge, x + 11, y + 4, 14, GOLD, bold=True)
                x += width + 8
        best = max(summary["reps"], key=summary["reps"].get)
        highlight = f"Most repetitions · {EXERCISES[best]}" if summary["reps"][best] else "No repetitions completed"
        peak = max((level for _, level in summary["timeline"]), default=0)
        view.text(f"{highlight}  ·  Best rhythm {summary['best_rhythm']}  ·  Peak {INTENSITIES[peak]}",
                  475, 581, 16, MUTED)

    @staticmethod
    def timeline(view, summary):
        left, top, width, height = 476, 435, 715, 55
        pg.draw.rect(view.canvas, NAVY, (left, top, width, height), border_radius=6)
        seconds = max(1, summary["total"])
        step = max(1, round(width / seconds))
        for second, level in summary["timeline"]:
            x = min(left + width - 1, left + round(second * width / seconds))
            bar_height = 8 + level * 13
            pg.draw.rect(view.canvas, COLORS[level], (x, top + height - bar_height,
                                                     min(step, left + width - x), bar_height))
        for i, name in enumerate(INTENSITIES):
            x = left + i * 168
            pg.draw.circle(view.canvas, COLORS[i], (x + 5, 508), 4)
            view.text(name, x + 15, 500, 14, MUTED)

    def history(self, view, console):
        self.dashboard_header(view, "Session history", console.profile)
        history = console.fitness_entries
        box(view.canvas, (72, 192, 1136, 405))
        if not history:
            view.text("Complete a Pulse Rush session to see it here.", 640, 293, 23, MUTED, True)
            return
        columns = (98, 360, 510, 660, 810, 958, 1080)
        for x, title in zip(columns, ("Session (UTC)", "Score", "Active", "Reps", "Coins", "Dodges", "Badges")):
            view.text(title, x, 211, 17, CYAN, bold=True)
        for i, (date, entry) in enumerate(history):
            y = 251 + i * 41
            values = (date[:16], entry["score"], f"{entry['active']:.1f}s", sum(entry["reps"].values()),
                      entry["coins"], entry["avoided"], len(entry["badges"]))
            for x, value in zip(columns, values):
                view.text(str(value), x, y, 18, INK)
        own = console.fitness_best or max(entry["score"] for _, entry in history)
        view.text(f"Personal best  {own:,}", 95, 610, 18, GOLD, bold=True)

    @staticmethod
    def dashboard_header(view, heading, subtitle):
        view.canvas.blit(gradient(), (0, 75), (0, 75, W, H - 75))
        view.text(subtitle, 59, 94, 19, CYAN, bold=True)
        view.text(heading, 56, 119, 47, INK, bold=True)
