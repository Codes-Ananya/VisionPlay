"""Resolution-independent Pygame television interface."""
from array import array
from functools import lru_cache
from math import cos, pi, sin
from textwrap import wrap

import pygame as pg
from .pulse_view import CAMERA_BOX, PulseView
from .games import GAMES

from .console import CALIBRATION

W, H = 1280, 720
INK = (246, 248, 252)
MUTED = (177, 193, 211)
DARK = (11, 17, 28)
PANEL = (23, 34, 50)
EDGE = (55, 72, 93)
MINT = (122, 236, 198)


@lru_cache(maxsize=8)
def football_sprite(size):
    radius = size * 3
    sprite = pg.Surface((radius * 2, radius * 2), pg.SRCALPHA)
    center = (radius, radius)

    def vertex(angle, distance):
        return (round(radius * (1 + cos(angle) * distance)),
                round(radius * (1 + sin(angle) * distance)))

    panel = (28, 34, 44)
    pg.draw.circle(sprite, INK, center, radius)
    angles = [-pi / 2 + i * 2 * pi / 5 for i in range(5)]
    for angle in angles:
        pg.draw.line(sprite, (132, 144, 158), vertex(angle, .39), vertex(angle, .77), 4)
        edge_panel = [vertex(angle, .72), vertex(angle - .24, .84)]
        edge_panel.extend(vertex(angle + offset, .99) for offset in (-.29, -.15, 0, .15, .29))
        edge_panel.append(vertex(angle + .24, .84))
        pg.draw.polygon(sprite, panel, edge_panel)
    pg.draw.polygon(sprite, panel, [vertex(angle, .39) for angle in angles])
    pg.draw.circle(sprite, panel, center, radius, 5)
    return pg.transform.smoothscale(sprite, (size * 2, size * 2))


@lru_cache(maxsize=1)
def runner_sky():
    sky = pg.Surface((W, H))
    night, horizon = (28, 34, 64), (185, 109, 123)
    for y in range(H):
        mix = min(1, max(0, (y - 100) / 460)) ** 1.4
        color = tuple(round(a + (b - a) * mix) for a, b in zip(night, horizon))
        pg.draw.line(sky, color, (0, y), (W, y))
    glow = pg.Surface((W, H), pg.SRCALPHA)
    for radius in range(172, 76, -2):
        alpha = round(55 * ((172 - radius) / 96) ** 2)
        pg.draw.circle(glow, (255, 180, 130, alpha), (967, 299), radius)
    sky.blit(glow, (0, 0))
    pg.draw.circle(sky, (255, 202, 146), (967, 299), 72)
    for x, y, length in ((82, 278, 121), (320, 224, 146), (552, 322, 129),
                         (742, 199, 96), (1012, 340, 142), (900, 371, 150)):
        pg.draw.line(sky, (174, 119, 140), (x, y), (x + length, y), 2)
        pg.draw.line(sky, (174, 119, 140), (x + 24, y + 9), (x + length - 12, y + 9))
    for x, y in ((144, 186), (248, 151), (538, 164), (681, 237), (865, 160), (1122, 207)):
        pg.draw.circle(sky, (227, 192, 176), (x, y), 2)
    return sky


class View:
    def __init__(self):
        self.pulse_view = None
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
            ball = football_sprite(size)
            self.canvas.blit(ball, ball.get_rect(center=point))
        elif key == "runner":
            self.draw_runner_character(x, y + size // 2, size, 2 * size)
        else:
            for factor, tone in ((1, color), (.67, DARK), (.32, INK)):
                pg.draw.circle(self.canvas, tone, point, size * factor)

    def draw(self, c, frame, status, fps, simulation, desktop_focus=None, desktop_play=False):
        scene = c.scene
        pulse_selected = c.game.key == "pulse"
        pulse_active = pulse_selected and scene == "game"
        if pulse_selected and self.pulse_view is None:
            self.pulse_view = PulseView()
        runner_active = scene == "game" and c.round.runner is not None
        full_preview = not (runner_active or pulse_active) and scene in {
            "game", "pause", "calibration", "playground", "lobby", "welcome",
        }
        preview_size = {
            "home": (250, 141), "auto_calibration": (640, 360),
        }.get(scene, (W, H) if full_preview else None)
        if pulse_active:
            preview_size = CAMERA_BOX[2:]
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
        if self.pulse_view is not None:
            self.pulse_view.audio(c)
        self.draw_header(status, fps, input_status)
        if pulse_selected and scene == "game":
            self.pulse_view.draw(self, c, self.preview)
        elif pulse_selected and scene == "lobby":
            self.pulse_view.lobby(self, c)
        elif pulse_selected and scene in {"results", "fitness_history", "fitness_clear"}:
            self.pulse_view.dashboard(self, c)
        elif scene == "auto_calibration":
            self.draw_auto_calibration(c.auto_calibration, simulation)
        elif scene == "game":
            self.draw_game(c, camera_input=not simulation and not desktop_play)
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
            for i in range(len(GAMES)):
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
            runner_timer = scene == "results" and c.round.runner is not None and control.key == "retry"
            if runner_timer:
                color = PANEL
                primary = False
            self.rect(control.box, color, radius=12)
            if runner_timer:
                x, y, w, h = control.box
                progress = c.results_elapsed / c.RUNNER_RESTART_SECONDS
                clip = self.canvas.get_clip()
                self.canvas.set_clip(pg.Rect(x * W, y * H, w * W * progress, h * H))
                self.rect(control.box, (38, 113, 100), radius=12)
                self.canvas.set_clip(clip)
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
        if runner_active:
            hint = ("Space to jump · Down to crouch · P to pause" if simulation or desktop_play
                    else "Raise your hand to jump · Return to your middle line · Lower it to crouch")
            self.text(hint, W // 2, 691, 16, INK, True)
        elif simulation:
            self.text("SIMULATION  ·  mouse moves / hold click to pinch  ·  2 joins player two",
                      W // 2, 691, 14, MUTED, True)
        elif desktop_play and scene == "game":
            self.text("Move the mouse to reach · P to pause",
                      W // 2, 691, 14, MUTED, True)
        elif scene == "lobby" and c.count == 1 and not pulse_selected:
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
            lines = ["Select Resume to continue the round."]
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

    def draw_game(self, c, *, camera_input=True):
        r = c.round
        if r.runner is not None:
            self.draw_runner(c, camera_input)
            return
        self.text(c.game.title, 40, 89, 29, bold=True)
        self.text(f"{max(0, r.duration - r.elapsed):04.1f} s", W // 2, 86, 36, MINT, True)
        if r.game.key == "goal":
            self.rect((.135, .47, .73, .49), c.game.color, radius=12, border=3)
        for i, (p, score) in enumerate(r.scores.items()):
            self.text(f"P{i + 1}   {score}", 43 + i * 130, 133, 24,
                      MINT if i == 0 else (248, 207, 136), bold=True)
        for item in r.items:
            color = (MINT if item.owner == r.participants[0] else (248, 207, 136)
                     ) if item.owner and len(r.participants) == 2 else c.game.color
            self.shape(c.game.key, self.point(item.point), color, 34)
        effects = r.effects if c.quality != "Low" or r.game.key == "goal" else r.effects[-3:]
        for point, born, label in effects:
            x, y = self.point(point)
            age = r.elapsed - born
            if label:
                if age <= .35:
                    pg.draw.circle(self.canvas, c.game.color, (x, y), 12 + int(age * 105), 3)
                self.draw_save_bubble(label, x, y, age, c.game.color)
                continue
            size = 12 + int(age * 105)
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
            message = "Show your upper body to resume"
        elif r.countdown > 0:
            message = f"Player {r.turn + 1} · {int(r.countdown + .99)}" if c.game.key == "goal" else (
                str(int(r.countdown + .99)))
        if message:
            self.text(message, W // 2, 281, 48, center=True, bold=True)

    def draw_runner_character(self, x, bottom, height, width, stride=0):
        top = bottom - height
        color, shade, cream = (241, 149, 79), (178, 82, 60), (255, 220, 170)
        for side in (-1, 1):
            foot_x = x + width * (.25 + stride) * side
            pg.draw.line(self.canvas, shade if side < 0 else color,
                         (x + width * .21 * side, bottom - height * .36),
                         (foot_x, bottom - 4), max(3, round(width * .10)))
            pg.draw.line(self.canvas, DARK, (foot_x, bottom - 4),
                         (foot_x + width * .12, bottom - 4), max(2, round(width * .07)))
        pg.draw.polygon(self.canvas, color, (
            (x - width * .25, top + height * .58),
            (x - width * .57, top + height * .51),
            (x - width * .77, top + height * .29),
            (x - width * .71, top + height * .64),
            (x - width * .45, top + height * .73),
        ))
        pg.draw.polygon(self.canvas, cream, (
            (x - width * .77, top + height * .29), (x - width * .58, top + height * .50),
            (x - width * .60, top + height * .60), (x - width * .71, top + height * .64),
        ))
        pg.draw.ellipse(self.canvas, shade, (x - width * .42, top + height * .44,
                                             width * .79, height * .36))
        pg.draw.ellipse(self.canvas, color, (x - width * .42, top + height * .39,
                                             width * .76, height * .32))
        pg.draw.polygon(self.canvas, shade, (
            (x + width * .03, top + height * .34), (x, top + height * .03),
            (x + width * .21, top + height * .26),
        ))
        pg.draw.polygon(self.canvas, color, (
            (x + width * .04, top + height * .52), (x + width * .05, top + height * .27),
            (x + width * .21, top + height * .24), (x + width * .35, top),
            (x + width * .42, top + height * .29), (x + width * .61, top + height * .44),
            (x + width * .31, top + height * .60),
        ))
        pg.draw.polygon(self.canvas, cream, (
            (x + width * .15, top + height * .38), (x + width * .61, top + height * .44),
            (x + width * .31, top + height * .60),
        ))
        pg.draw.line(self.canvas, (101, 224, 205), (x + width * .05, top + height * .49),
                     (x + width * .31, top + height * .64), max(3, round(width * .085)))
        pg.draw.circle(self.canvas, DARK, (x + width * .36, top + height * .34), 3)
        pg.draw.circle(self.canvas, DARK, (x + width * .58, top + height * .44), 2)

    def draw_runner(self, c, camera_input):
        r = c.round
        runner = r.runner
        ground = round(runner.GROUND * H)
        self.canvas.blit(runner_sky(), (0, 75), (0, 75, W, H - 75))
        for color, rim, offset, base, period in (
            ((96, 71, 107), (146, 100, 125), runner.distance * 105, ground - 135, 184),
            ((139, 79, 99), (185, 115, 125), runner.distance * 230, ground - 64, 118),
        ):
            ridge = [(x, base + round(33 * sin((x + offset) / period)
                                      + 11 * sin((x + offset) / (period * .41))))
                     for x in range(0, W + 1, 16)]
            pg.draw.polygon(self.canvas, color, ridge + [(W, ground), (0, ground)])
            pg.draw.lines(self.canvas, rim, False, ridge, 2)
        pg.draw.rect(self.canvas, (35, 34, 55), (0, ground, W, H - ground))
        pg.draw.rect(self.canvas, (73, 53, 76), (0, ground, W, 42))
        pg.draw.line(self.canvas, (244, 170, 113), (0, ground), (W, ground), 3)
        for x in range(-80, W, 80):
            x = x - round(runner.distance * W) % 80
            pg.draw.line(self.canvas, (142, 91, 106), (x, ground + 17), (x + 19, ground + 17), 2)
            pg.draw.line(self.canvas, (107, 75, 100), (x + 31, ground + 33),
                         (x + 41, ground + 33), 2)

        for obstacle in runner.obstacles:
            left, right, low, high = obstacle.bounds
            x = round(obstacle.x * W)
            top, bottom = ground - round(high * H), ground - round(low * H)
            if obstacle.kind == "cactus":
                green, light, shade = (79, 168, 137), (153, 220, 161), (48, 109, 109)
                pg.draw.ellipse(self.canvas, (60, 43, 67), (x - 27, bottom + 3, 54, 9))
                pg.draw.rect(self.canvas, green, (x - 8, top, 16, bottom - top), border_radius=8)
                pg.draw.line(self.canvas, light, (x - 3, top + 8), (x - 3, bottom - 4), 2)
                pg.draw.line(self.canvas, shade, (x + 4, top + 8), (x + 4, bottom - 4), 3)
                for side, lift in ((-1, 24), (1, 36)):
                    arm = x + side * (right - left) * W * .37
                    pg.draw.lines(self.canvas, green, False,
                                  [(x, bottom - lift), (arm, bottom - lift),
                                   (arm, bottom - lift - 16)], 10)
                    pg.draw.circle(self.canvas, green, (arm, bottom - lift - 16), 5)
                    pg.draw.line(self.canvas, light, (arm - 2, bottom - lift - 17),
                                 (arm - 2, bottom - lift - 4), 2)
                for side, offset in ((-1, 19), (1, 28), (-1, 50), (1, 58)):
                    pg.draw.line(self.canvas, light, (x + side * 7, top + offset),
                                 (x + side * 11, top + offset - 3))
            else:
                center = (top + bottom) // 2
                wing = round(16 * sin(r.elapsed * 18))
                pg.draw.polygon(self.canvas, (113, 102, 172), (
                    (x - 13, center + 5), (x - 21, top - wing // 2), (x - 3, top + 7),
                    (x + 16, center + 9),
                ))
                pg.draw.polygon(self.canvas, (210, 179, 235), (
                    (x - 16, center + 4), (x + 43, top + wing), (x + 36, center + wing // 3),
                    (x + 22, center + 7), (x + 7, bottom - 5), (x - 5, center + 11),
                ))
                pg.draw.line(self.canvas, (250, 211, 234), (x + 43, top + wing),
                             (x - 15, center + 5), 2)
                pg.draw.ellipse(self.canvas, (155, 135, 204), (x - 28, center - 2, 46, 20))
                pg.draw.polygon(self.canvas, (254, 197, 135), (
                    (x - 24, center + 2), (x - 46, center + 12), (x - 24, center + 11),
                ))
                pg.draw.circle(self.canvas, DARK, (x - 22, center + 5), 2)
        self.draw_runner_character(
            round(runner.X * W), ground - round(runner.height * H),
            round(runner.body_height * H), round(runner.HALF_WIDTH * W * 2),
            .13 * sin(runner.distance * 78) if not runner.height and not runner.crouching else 0,
        )
        self.text(c.game.title, 40, 89, 31, bold=True)
        self.text(f"{r.scores[r.active[0]]} points", W // 2, 89, 29, MINT, True, True)
        self.text(f"{runner.speed / runner.speed_at(0):.1f}× speed", 1060, 91, 25, bold=True)
        visible = any(p.ident in r.active for p in c.snapshot.players)
        if camera_input:
            self.draw_runner_guide(runner.hand_guide, visible)
        if not visible:
            self.text("Show your upper body to resume", W // 2, 260, 42, center=True, bold=True)
        elif r.countdown > 0:
            self.text(str(int(r.countdown + .99)), W // 2, 225, 68, center=True, bold=True)
            if camera_input:
                self.text("Hold one hand at a comfortable middle height", W // 2, 317, 24,
                          center=True)
        elif runner.hand_guide is None:
            self.text("Show one hand to set your middle line", W // 2, 260, 32,
                      center=True, bold=True)

    def draw_runner_guide(self, guide, visible):
        panel = pg.Rect(40, 143, 191, 164)
        pg.draw.rect(self.canvas, DARK, panel, border_radius=12)
        pg.draw.rect(self.canvas, EDGE, panel, width=1, border_radius=12)
        title = "Hand height"
        if guide is not None and visible:
            if not any(side == guide.control_side for side, _ in guide.hands):
                title = f"Show {guide.control_side} hand"
            elif not guide.armed and guide.command is None:
                title = "Return to middle"
        self.text(title, 54, 151, 17, bold=True)
        for y, label in ((191, "Jump"), (224, "Middle"), (257, "Crouch")):
            color = MINT if label == "Middle" else EDGE
            pg.draw.line(self.canvas, color, (126, y), (217, y), 2)
            self.text(label, 54, y - 9, 15, MINT if label == "Middle" else MUTED)
        self.text("L", 151, 283, 13, MUTED, True)
        self.text("R", 193, 283, 13, MUTED, True)
        if guide is None or not visible or not guide.hands:
            self.text("Show a hand", 171, 209, 15, INK, True)
            return
        for side, height in guide.hands:
            x = 151 if side == "left" else 193
            span = guide.neutral - guide.raised if height < guide.neutral else (
                guide.lowered - guide.neutral)
            scale = 33 / max(.001, span)
            y = max(178, min(273, round(224 + (height - guide.neutral) * scale)))
            active = side == guide.control_side
            pg.draw.circle(self.canvas, DARK, (x, y), 10)
            pg.draw.circle(self.canvas, MINT if active else MUTED, (x, y), 7, 0 if active else 2)

    def draw_save_bubble(self, label, x, y, age, color):
        text = self.text_image(label, 24, INK, True)
        bubble = text.get_rect().inflate(28, 14)
        bubble.midbottom = x, max(125, y - 22 - round(age * 50))
        bubble.clamp_ip(pg.Rect(12, 82, W - 24, H - 94))
        tip_x = max(bubble.left + 14, min(x, bubble.right - 14))
        pg.draw.polygon(self.canvas, color, (
            (tip_x - 8, bubble.bottom - 2), (tip_x + 8, bubble.bottom - 2),
            (tip_x, bubble.bottom + 9),
        ))
        pg.draw.rect(self.canvas, DARK, bubble, border_radius=12)
        pg.draw.rect(self.canvas, color, bubble, width=2, border_radius=12)
        self.canvas.blit(text, text.get_rect(center=bubble.center))
