"""Resolution-independent Pygame television interface."""
from array import array
from functools import lru_cache
from math import pi, sin
from textwrap import wrap

import pygame as pg

from .console import CALIBRATION

W, H = 1280, 720
INK = (246, 248, 252)
MUTED = (177, 193, 211)
DARK = (11, 17, 28)
PANEL = (23, 34, 50)
EDGE = (55, 72, 93)
MINT = (122, 236, 198)


class View:
    def __init__(self):
        self.canvas = pg.Surface((W, H))
        self.fonts = {}
        self.preview = None
        self.stamp = None
        self.dotted = self.canvas.copy()
        self.dotted.fill(DARK)
        for x in range(32, W, 40):
            for y in range(94, H, 40):
                pg.draw.circle(self.dotted, (24, 36, 55), (x, y), 1)
        self.shades = {}
        for alpha in (32, 80, 164):
            shade = pg.Surface((W, H), pg.SRCALPHA)
            shade.fill((9, 16, 31, alpha))
            self.shades[alpha] = shade
        self.sound = None
        self.last_score = 0
        self.session = None
        if pg.mixer.get_init() and pg.mixer.get_init()[1] == -16:
            rate, _, channels = pg.mixer.get_init()
            samples = array("h")
            for i in range(rate // 12):
                value = int(9500 * sin(2 * pi * (550 + i / 8) * i / rate)
                            * (1 - i / (rate // 12)))
                samples.extend([value] * channels)
            self.sound = pg.mixer.Sound(buffer=samples.tobytes())

    @lru_cache(maxsize=256)
    def text_image(self, value, size, color, bold):
        key = size, bold
        if key not in self.fonts:
            self.fonts[key] = pg.font.SysFont("dejavusans", size, bold=bold)
        return self.fonts[key].render(value, True, color)

    def text(self, value, x, y, size=28, color=INK, center=False, bold=False):
        image = self.text_image(value, size, color, bold)
        self.canvas.blit(image, image.get_rect(midtop=(x, y) if center else
                                               (x + image.get_width() // 2, y)))

    def rect(self, box, color, radius=16, border=0):
        x, y, w, h = box
        pg.draw.rect(self.canvas, color, (x * W, y * H, w * W, h * H), border,
                     border_radius=radius)

    def point(self, point):
        return int(point[0] * W), int(point[1] * H)

    def draw_header(self, status, fps, input_status):
        camera_status, _, metrics = status.partition(" · ")
        active = camera_status in {"Camera connected", "Video replay", "Synthetic tracking"}
        indicator = MINT if active else (242, 184, 102)
        self.rect((0, 0, 1, .104), DARK, 0)
        pg.draw.line(self.canvas, EDGE, (0, 74), (W, 74))
        pg.draw.rect(self.canvas, MINT, (40, 24, 4, 27), border_radius=2)
        self.text("VisionPlay", 58, 18, 30, bold=True)
        pg.draw.circle(self.canvas, indicator, (481, 37), 5)
        self.text(camera_status, 496, 25, 17, INK, bold=True)
        self.text(input_status, 788, 25, 17, MUTED)
        self.text(f"{metrics}  ·  {fps:.0f} FPS" if metrics else f"{fps:.0f} FPS",
                  1003, 25, 16, MUTED)

    def shape(self, key, point, color, size):
        x, y = point
        if key == "balloon":
            pg.draw.line(self.canvas, INK, (x, y + size), (x - 5, y + size * 2), 2)
            pg.draw.ellipse(self.canvas, color, (x - size, y - size, size * 2, size * 2.25))
            pg.draw.ellipse(self.canvas, INK, (x - size * .54, y - size * .63,
                                              size * .34, size * .49))
        elif key == "goal":
            pg.draw.circle(self.canvas, INK, point, size)
            pg.draw.circle(self.canvas, DARK, point, size * .43)
            pg.draw.circle(self.canvas, color, point, size, 4)
        elif key == "dodge":
            pg.draw.polygon(self.canvas, color, [(x, y - size), (x + size, y + size),
                                                 (x - size, y + size)])
        elif key == "magic":
            pg.draw.polygon(self.canvas, color, [(x, y - size), (x + size // 2, y),
                                                 (x, y + size), (x - size // 2, y)])
            pg.draw.line(self.canvas, INK, (x, y - size // 2), (x, y + size // 2), 2)
        else:
            for factor, tone in ((1, color), (.67, DARK), (.32, INK)):
                pg.draw.circle(self.canvas, tone, point, size * factor)

    def draw(self, c, frame, status, fps, simulation, desktop_focus=None, desktop_play=False):
        scene = c.scene
        full_preview = scene in {"game", "pause", "calibration", "playground", "lobby", "welcome"}
        preview_size = {
            "home": (250, 141), "auto_calibration": (640, 360),
        }.get(scene, (W, H) if full_preview else None)
        self.canvas.fill(DARK)
        if frame is None:
            self.preview = self.stamp = None
        elif preview_size and (frame[0], preview_size) != self.stamp:
            self.stamp = frame[0], preview_size
            rgb = frame[1]
            # Downsample before converting to a Pygame surface.
            width, height = preview_size
            rgb = rgb[::max(1, rgb.shape[0] // (2 * height)),
                      ::max(1, rgb.shape[1] // (2 * width))]
            surface = pg.image.frombuffer(rgb.copy().data, (rgb.shape[1], rgb.shape[0]), "RGB")
            self.preview = pg.transform.smoothscale(surface.convert(), preview_size)
        if full_preview and self.preview is not None:
            self.canvas.blit(self.preview, (0, 0))
            shade = 32 if scene == "calibration" else 80 if scene == "game" else 164
            self.canvas.blit(self.shades[shade], (0, 0))
        elif scene != "game":
            self.canvas.blit(self.dotted, (0, 0))
        players = c.snapshot.players if c.snapshot else ()
        if desktop_play:
            input_status = "Mouse / keyboard"
        elif scene in {"game", "lobby"} or simulation:
            input_status = f"{len(players)} tracked"
        elif frame is not None:
            input_status = "Hand ready" if any(p.hands for p in players) else "Show a hand"
        else:
            input_status = "Mouse / keyboard ready"
        self.draw_header(status, fps, input_status)
        if scene == "auto_calibration":
            self.draw_auto_calibration(c.auto_calibration, simulation)
        elif scene == "game":
            self.draw_game(c)
        elif scene == "welcome":
            self.text("Motion arcade", W // 2, 210, 68, center=True, bold=True)
            self.text("Pinch and release, click, or press Enter to select.",
                      W // 2, 313, 25, MUTED, True)
        elif scene == "home":
            self.text("Game library", 96, 106, 47, bold=True)
            self.text(c.profile, 1110, 122, 22, MINT, center=True)
            game = c.game
            self.rect((.16, .28, .68, .405), PANEL, 25)
            self.rect((.16, .28, .68, .405), EDGE, 25, 1)
            pg.draw.rect(self.canvas, DARK, (253, 235, 274, 165), border_radius=12)
            if self.preview:
                self.canvas.blit(self.preview, (265, 247))
            else:
                self.shape(game.key, (390, 315), game.color, 47)
            self.text(game.title, 550, 251, 37, bold=True)
            self.text(game.description, 550, 319, 19, MUTED)
            self.text(("1–2 players" if len(game.players) == 2 else "1 player") + "   ·   " +
                      ["Easy", "Normal", "Hard"][c.difficulty - 1], 550, 370, 21, game.color)
            for i in range(5):
                pg.draw.circle(self.canvas, MINT if i == c.index else MUTED,
                               (601 + i * 19, 480), 4)
        else:
            self.draw_scene(c)
        for control in c.controls():
            highlighted = control.key in (c.hover, desktop_focus)
            primary = control.primary
            if scene == "home":
                primary = control.key == "solo"
            elif scene == "settings":
                primary = control.key == "playground"
            color = MINT if primary else (43, 60, 78) if highlighted else PANEL
            self.rect(control.box, color, radius=12)
            if highlighted:
                self.rect(control.box, INK if primary else MINT, radius=12, border=3)
            elif not primary:
                self.rect(control.box, EDGE, radius=12, border=1)
            x, y, w, h = control.box
            size = min(25, int(w * W / max(len(control.title), 3) * 1.5))
            self.text(control.title, int((x + w / 2) * W), int((y + h / 2) * H) - size // 2,
                      size, DARK if primary else INK, center=True, bold=True)
        if c.message:
            self.text(c.message, W // 2, 606, 18, MINT, True)
        if c.cursor:
            point = self.point(c.cursor)
            progress = c.context.navigation.progress
            pg.draw.circle(self.canvas, DARK, point, 15)
            pg.draw.circle(self.canvas, MINT, point, 12, 3)
            if progress >= 1:
                pg.draw.circle(self.canvas, MINT, point, 7)
                pg.draw.circle(self.canvas, INK, point, 20, 4)
            elif progress:
                x, y = point
                pg.draw.arc(self.canvas, INK, (x - 20, y - 20, 40, 40), 0, progress * 2 * pi, 4)
        if simulation:
            self.text("SIMULATION  ·  mouse moves / hold click to pinch  ·  2 joins player two",
                      W // 2, 691, 14, MUTED, True)
        elif desktop_play and scene == "game":
            self.text("Mouse to move · Hold click to pinch · Down to duck · P to pause",
                      W // 2, 691, 14, MUTED, True)
        elif scene == "lobby" and c.count == 1:
            self.text("Press Space to join with mouse and keyboard", W // 2, 609, 19, MUTED, True)
        return self.canvas

    def draw_auto_calibration(self, calibration, simulation):
        stage = len(calibration.points)
        ready = calibration.bounds is not None
        self.text("Calibration complete" if ready else "Auto-calibrate", 80, 152, 40, bold=True)
        if ready:
            text = "Save this range for your profile, or try again."
        else:
            self.text(f"Position {stage + 1} of 3", 80, 223, 20, MINT, bold=True)
            text = calibration.PROMPTS[stage]
        for i, line in enumerate(wrap(text, width=32)):
            self.text(line, 80, 266 + i * 33, 23)
        if not ready:
            self.text(calibration.hint, 80, 392, 19, MUTED)
            pg.draw.rect(self.canvas, EDGE, (80, 436, 364, 8), border_radius=4)
            if calibration.progress:
                pg.draw.rect(self.canvas, MINT,
                             (80, 436, round(364 * calibration.progress), 8), border_radius=4)
        box = pg.Rect(560, 144, 640, 360)
        pg.draw.rect(self.canvas, PANEL, box)
        if self.preview is not None:
            self.canvas.blit(self.preview, box.topleft)
        else:
            hint = "Mouse preview" if simulation else "Waiting for video"
            self.text(hint, box.centerx, box.centery - 12, 23, MUTED, True)
        pg.draw.rect(self.canvas, EDGE, box, 2)

        def to_preview(point):
            x, y = point
            return round(box.x + x * (box.width - 1)), round(box.y + y * (box.height - 1))

        if ready:
            first, last = map(to_preview, calibration.points[1:])
            pg.draw.rect(self.canvas, MINT, (*first, last[0] - first[0], last[1] - first[1]), 2)
        for point in calibration.points:
            pg.draw.circle(self.canvas, DARK, to_preview(point), 8)
            pg.draw.circle(self.canvas, MINT, to_preview(point), 5)
        if calibration.pointer is not None and not ready:
            point = to_preview(calibration.pointer)
            pg.draw.circle(self.canvas, DARK, point, 13, 4)
            pg.draw.circle(self.canvas, MINT, point, 11, 3)

    def draw_scene(self, c):
        titles = {"settings": "Settings", "profiles": "Player profiles",
                  "scores": "Leaderboard", "help": "How to play", "lobby": c.game.title,
                  "calibration": f"Calibration · {c.step + 1} of 8", "playground": "Playground",
                  "choice": "Choose a theme", "modal": "Confirm selection", "pause": "Paused",
                  "results": "Round complete", "exit": "Exit VisionPlay?",
                  "keyboard": "Enter a nickname"}
        if c.scene == "calibration" and self.preview is not None:
            self.rect((.09, .14, .82, .26), DARK, 18)
            self.rect((.09, .14, .82, .26), EDGE, 18, 1)
        self.text(titles.get(c.scene, ""), W // 2, 115, 49, center=True, bold=True)
        lines = []
        if c.scene == "lobby":
            lines = [f"Raise one hand above your head to join · {c.count} player(s)",
                     f"{len(c.lobby_ready)} raising a hand", c.game.description]
        elif c.scene == "pause":
            lines = ["Resume when your play area is clear."]
        elif c.scene == "keyboard":
            lines = [c.nickname or "Choose up to 12 characters"]
        elif c.scene == "help":
            lines = ["Point with your index finger. Pinch, hold, and release to select.",
                     "Pinch and drag to scroll or browse. Dwell is available in Settings.",
                     "Hold both hands above your head for one second to pause.",
                     "Clear furniture and keep enough space to reach comfortably."]
        elif c.scene == "settings":
            lines = ["Changes are saved to your profile."]
            labels = {"difficulty": "Difficulty", "duration": "Round length",
                      "selection": "Selection"}
            for control in c.controls()[:3]:
                x, y, width, _ = control.box
                self.text(labels[control.key], (x + width / 2) * W, y * H - 30,
                          18, MUTED, True)
        elif c.scene == "calibration":
            lines = list(CALIBRATION[c.step])
            if c.capture_corner:
                lines.append("Hold your fingertip at the corner for 2½ seconds.")
            elif c.step == 3:
                lines.append("Capture upper-left first, then capture lower-right.")
        elif c.scene == "results":
            r = c.round
            if c.count == 2:
                lines.append("Draw" if len(r.winners) == 2 else
                             f"Player {r.participants.index(r.winners[0]) + 1} wins")
            personal_best = dict(c.store.best(c.game.key)).get(c.profile)
            for i, (p, score) in enumerate(r.scores.items(), 1):
                line = f"Player {i}  ·  {score} points"
                if i == 1 and personal_best is not None:
                    line += f"  ·  Best {personal_best}"
                if r.game.key == "reaction":
                    hits = r.hits[p]
                    attempts = hits + r.missed[p]
                    if attempts:
                        line += f"  ·  {hits / attempts:.0%} accuracy"
                    if hits:
                        line += f"  ·  {r.reaction[p] / hits:.2f} s average"
                lines.append(line)
        elif c.scene == "scores":
            lines = [c.game.title] + [f"{name}     {score}" for name, score in c.store.best(c.game.key)]
            if len(lines) == 1:
                lines.append("Play a round to set a score.")
        elif c.scene == "playground":
            self.text("Home  /  Settings  /  Playground", 70, 89, 16, MUTED)
            self.rect((.22, .60, .53, .24), PANEL)
            for i in range(4):
                self.text(f"Navigation exercise {int(c.scroll) + i + 1}", 315, 447 + 35 * i,
                          21)
        for i, line in enumerate(lines):
            y = 180 + i * 33 if c.scene == "calibration" else (
                206 + i * (36 if c.scene == "scores" else 49))
            self.text(line, W // 2, y, 23, INK, True)

    def draw_game(self, c):
        r = c.round
        self.text(c.game.title, 40, 89, 29, bold=True)
        self.text(f"{max(0, r.duration - r.elapsed):04.1f} s", W // 2, 86, 36, MINT, True)
        if r.game.key == "dodge":
            self.text(f"Lives  {r.lives}", 1020, 91, 23)
            pg.draw.line(self.canvas, MUTED, (180, int(.69 * H)), (1100, int(.69 * H)), 2)
        if r.game.key == "goal":
            pg.draw.rect(self.canvas, c.game.color, (245, 267, 790, 420), 4, border_radius=12)
        for i, (p, score) in enumerate(r.scores.items()):
            self.text(f"P{i + 1}   {score}", 43 + i * 130, 133, 24,
                      MINT if i == 0 else (248, 207, 136), bold=True)
        for item in r.items:
            color = (MINT if item.owner == r.participants[0] else (248, 207, 136)
                     ) if item.owner and len(r.participants) == 2 else c.game.color
            self.shape(c.game.key, self.point(item.point), color, 34)
        for shot in r.shots:
            pg.draw.circle(self.canvas, MINT, self.point(shot.point), 14)
        for point, born in r.effects if c.quality != "Low" else r.effects[-3:]:
            x, y = self.point(point)
            size = 12 + int((r.elapsed - born) * 105)
            pg.draw.circle(self.canvas, c.game.color, (x, y), size, 3)
            if c.quality != "Low":
                for i in range(6):
                    pg.draw.circle(self.canvas, INK,
                                   (x + int(size * sin(i * pi / 3)),
                                    y + int(size * sin(i * pi / 3 + pi / 2))), 3)
        if self.session != c.session:
            self.session, self.last_score = c.session, 0
        score = sum(r.scores.values())
        if self.sound and score > self.last_score:
            self.sound.play()
        self.last_score = score
        visible = {p.ident for p in c.snapshot.players}
        for p in c.snapshot.players:
            if p.ident in r.participants:
                color = MINT if p.ident == r.participants[0] else (248, 207, 136)
                for hand in p.hands:
                    pg.draw.circle(self.canvas, color, self.point(hand.index), 13, 4)
        message = ""
        if not set(r.active).issubset(visible):
            message = "Tracking paused · step back into view"
        elif r.countdown > 0:
            message = f"Player {r.turn + 1} · {int(r.countdown + .99)}" if c.game.key == "goal" else (
                str(int(r.countdown + .99)))
        if message:
            self.text(message, W // 2, 281, 48, center=True, bold=True)
