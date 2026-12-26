"""The console state machine is shared by live play and the replay harness."""
import sqlite3
from dataclasses import dataclass, replace
from math import ceil, dist
from uuid import uuid4

from .calibration import AutoCalibration
from .games import GAMES, Round
from .gestures import Action, InputContext, runner_hand_guide
from .pulse import full_body


@dataclass(frozen=True)
class Control:
    key: str
    title: str
    box: tuple
    primary: bool = False


CALIBRATION = [
    ("Camera", "Place the camera near the middle of the TV and check the preview."),
    ("Framing", "Keep your head, torso, and both hands in view. Waist-up is fine."),
    ("Hand visibility", "Raise one hand and check that the cursor follows your index finger."),
    ("Pointing", "Point to the upper-left and then the lower-right of your comfortable reach."),
    ("Selection", "Point at a control, pinch until the ring fills, then release."),
    ("Scrolling", "Pinch and drag vertically in the playground to move the list."),
    ("Browsing", "Pinch and drag sideways or use the arrow controls."),
    ("Finish", "Save your calibration and return home."),
]


def shoulder_span(player):
    return dist(*player.shoulders)


class Console:
    RUNNER_RESTART_SECONDS = 3

    def __init__(self, store, seed=7, duration=None):
        self.store, self.seed, self.duration_override = store, seed, duration
        self.context = InputContext()
        self.scene = "welcome"
        self.profile = "Guest"
        self.index = 0
        self.round = None
        self.count = 1
        self.hover = None
        self.cursor = None
        self.snapshot = None
        self.scroll = 0
        self.step = 0
        self.nickname = ""
        self.lobby_ready = {}
        self.session = None
        self.message = ""
        self.capture_corner = False
        self.corners = []
        self.auto_calibration = None
        self.events = []
        self.results_elapsed = 0
        self.load_preferences()

    def load_preferences(self):
        self.pulse_volume = self.store.get(self.profile, "pulse_volume", 70)
        if self.pulse_volume not in (70, 100, 0, 35):
            self.pulse_volume = 70
        self.pulse_low = self.store.get(self.profile, "pulse_low", True)
        self.pulse_length = self.store.get(self.profile, "pulse_length", 120)
        if self.pulse_length not in (60, 120, 180):
            self.pulse_length = 120
        choices = {"difficulty": (1, 2, 3), "duration": (15, 30, 60),
                   "selection": ("pinch", "dwell"),
                   "quality": ("Low", "Balanced", "High"), "mirror": (True, False),
                   "adaptive": (True, False), "sensitivity": ("Normal", "Wide", "Tight")}
        for key, allowed in choices.items():
            value = self.store.get(self.profile, key, allowed[0])
            setattr(self, key, value if value in allowed else allowed[0])
        bounds = self.store.get(self.profile, "bounds", [0, 0, 1, 1])
        self.bounds = [0, 0, 1, 1]
        if (isinstance(bounds, list) and len(bounds) == 4
                and all(type(v) in (float, int) and 0 <= v <= 1 for v in bounds)
                and bounds[2] - bounds[0] >= .22 and bounds[3] - bounds[1] >= .22):
            self.bounds = bounds

    @property
    def game(self):
        return GAMES[self.index]

    def go(self, scene):
        if scene != "auto_calibration":
            self.auto_calibration = None
        self.scene = scene
        self.results_elapsed = 0
        self.events.append(scene)
        self.context.switch("gameplay" if scene == "game" else "navigation")
        self.hover, self.cursor = None, None
        self.capture_corner = False
        self.message = ""
        if scene == "lobby":
            self.lobby_ready.clear()
        if scene == "pause" and self.round and self.round.pulse:
            self.round.pulse.interrupt()
        if scene == "fitness_history":
            self.load_fitness_page(0)
            self.fitness_best = dict(self.store.best("pulse")).get(self.profile)

    def load_fitness_page(self, page):
        self.fitness_page = page
        entries = self.store.fitness_history(self.profile, 9, page * 8)
        self.fitness_entries, self.fitness_more = entries[:8], len(entries) > 8

    def controls(self):
        def button(key, label, x, y, w, h=.077, primary=False):
            return Control(key, label, (x, y, w, h), primary)

        def row(items, y):
            width = min(.27, .84 / len(items) - .012)
            left = (.5 - (width + .012) * len(items) / 2) + .006
            return [button(key, title, left + (width + .012) * i, y, width,
                           primary=i == 0)
                    for i, (key, title) in enumerate(items)]

        back = [button("home", "Home", .05, .89, .15)]
        if self.scene == "welcome":
            return row([("home", "Play as Guest"), ("profiles", "Profiles")], .66)
        if self.scene == "home":
            return (row([("solo", "Play solo"), ("duo", "Two players")] if 2 in self.game.players
                        else [("solo", "Play solo")], .72)
                    + [button("prev", "‹", .07, .46, .075), button("next", "›", .855, .46, .075)]
                    + row([(s, s.title()) for s in
                           ("profiles", "scores", "settings", "calibration", "help", "exit")], .87))
        if self.game.key == "pulse":
            volume = self.pulse_volume
            audio = "Muted" if volume == 0 else f"Audio {volume}%"
            if self.scene == "lobby":
                impact = "Heel raises" if self.pulse_low else "Jumps"
                minutes = self.pulse_length // 60
                return row([("pulse_impact", impact), ("pulse_audio", audio),
                            ("pulse_length", f"{minutes} min"),
                            ("fitness_history", "History")], .76) + back
            if self.scene == "pause":
                return row([("resume", "Resume"), ("pulse_finish", "Finish session"),
                            ("pulse_audio", audio)], .66) + back
            if self.scene == "results":
                return row([("retry", "Play again"), ("fitness_history", "History"),
                            ("home", "Home")], .89)
            if self.scene == "fitness_history":
                items = [("pulse_lobby", "Play"), ("fitness_clear", "Clear history"), ("home", "Home")]
                if self.fitness_page > 0:
                    items.insert(0, ("fitness_newer", "Newer"))
                if self.fitness_more:
                    items.insert(0, ("fitness_older", "Older"))
                return row(items, .89)
            if self.scene == "fitness_clear":
                return row([("fitness_confirm", "Clear Pulse Rush history"),
                            ("fitness_history", "Cancel")], .66)
        if self.scene == "settings":
            return (row([("difficulty", ["Easy", "Normal", "Hard"][self.difficulty - 1]),
                         ("duration", f"{self.duration} seconds"),
                         ("selection", self.selection.title())], .47)
                    + row([("quality", self.quality), ("mirror", "Mirror on" if self.mirror else "Mirror off"),
                         ("adaptive", "Adaptive on" if self.adaptive else "Adaptive off"),
                         ("sensitivity", f"Pinch: {self.sensitivity}")], .59)
                    + row([("playground", "Navigation playground")], .72) + back)
        if self.scene == "profiles":
            profiles = self.store.profiles()
            pages = max(1, (len(profiles) + 7) // 8)
            page = int(self.scroll) % pages
            return [button("profile:" + n, n, .12 + (i % 4) * .195,
                           .35 + (i // 4) * .12, .18)
                    for i, n in enumerate(profiles[8 * page:8 * page + 8])] + row(
                        [("new", "New profile"), ("profile_page", "More profiles")], .68) + back
        if self.scene == "keyboard":
            return [button("char:" + n, n, .14 + (i % 9) * .081,
                           .36 + (i // 9) * .10, .074, .075)
                    for i, n in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")] + row(
                        [("save_name", "Save"), ("erase", "Delete"), ("profiles", "Cancel")], .80)
        if self.scene == "calibration":
            items = [("advance", "Save" if self.step == 7 else "Next")]
            if self.step == 0:
                items = [("auto_calibration", "Auto-calibrate"), ("advance", "Manual setup")]
            if self.step == 3:
                items.append(("corner", "Capture corner"))
            return row(items, .76) + back
        if self.scene == "auto_calibration":
            if self.auto_calibration.bounds is not None:
                return row([("save_auto_calibration", "Save calibration"),
                            ("auto_calibration", "Try again")], .76) + back
            return [button("calibration", "Cancel", .05, .89, .15)]
        if self.scene == "playground":
            return (row([("modal", "Open dialog"), ("choice", "Choose theme")], .34)
                    + row([("prev", "‹"), ("card", self.game.title), ("next", "›")], .48)
                    + [button("up", "↑", .77, .64, .09), button("down", "↓", .77, .74, .09)]
                    + back)
        if self.scene == "choice":
            return row([("theme:Coral", "Coral"), ("theme:Mint", "Mint"),
                        ("playground", "Cancel")], .64)
        if self.scene == "modal":
            return row([("confirm", "Confirm"), ("playground", "Cancel")], .64)
        if self.scene == "pause":
            return row([("resume", "Resume"), ("retry", "Restart"), ("home", "Home")], .66)
        if self.scene == "results":
            title = "Rematch" if self.count == 2 else "Play again"
            if self.round.runner is not None:
                seconds = ceil(self.RUNNER_RESTART_SECONDS - self.results_elapsed)
                title = f"Play again · {seconds}"
            return row([("retry", title),
                        ("home", "Home")], .76)
        if self.scene == "game":
            return []
        if self.scene == "exit":
            return row([("quit", "Yes, exit"), ("home", "Cancel")], .64)
        return back

    def hit(self, point):
        x, y = point
        for control in self.controls():
            left, top, width, height = control.box
            if left <= x <= left + width and top <= y <= top + height:
                return control.key
        return None

    def dispatch(self, key):
        if key == "pulse_audio":
            levels = (70, 100, 0, 35)
            self.pulse_volume = levels[(levels.index(self.pulse_volume) + 1) % 4]
            self.store.put(self.profile, "pulse_volume", self.pulse_volume)
        elif key == "pulse_length":
            lengths = (60, 120, 180)
            self.pulse_length = lengths[(lengths.index(self.pulse_length) + 1) % 3]
            self.store.put(self.profile, "pulse_length", self.pulse_length)
        elif key == "pulse_impact":
            self.pulse_low = not self.pulse_low
            self.store.put(self.profile, "pulse_low", self.pulse_low)
        elif key in {"fitness_history", "fitness_clear"}:
            self.go(key)
        elif key in {"fitness_newer", "fitness_older"}:
            self.load_fitness_page(self.fitness_page + (1 if key == "fitness_older" else -1))
        elif key == "fitness_confirm":
            self.store.clear_fitness(self.profile)
            self.go("fitness_history")
        elif key == "pulse_lobby":
            self.count = 1
            self.go("lobby")
        elif key == "pulse_finish":
            self.finish_pulse()
        elif key in {"prev", "next"}:
            self.index = (self.index + (1 if key == "next" else -1)) % len(GAMES)
        elif key == "retry" and self.scene == "results" and self.round.runner is not None:
            self.start_round(self.round.participants, runner_retry=True)
        elif key in {"solo", "duo", "retry"}:
            if key != "retry":
                self.count = 2 if key == "duo" else 1
            self.go("lobby")
        elif key in {"home", "settings", "profiles", "scores", "help", "playground",
                     "modal", "choice", "exit", "quit"}:
            if key == "home":
                self.round = None
            self.go(key)
        elif key == "resume" and self.round:
            self.go("game")
        elif key == "calibration":
            self.step, self.corners = 0, []
            self.go(key)
        elif key == "auto_calibration":
            self.auto_calibration = AutoCalibration()
            self.go(key)
        elif key == "save_auto_calibration" and self.auto_calibration is not None:
            bounds = self.auto_calibration.bounds
            if bounds is not None:
                self.store.put(self.profile, "bounds", bounds)
                self.bounds = bounds
                self.go("home")
                self.message = "Pointing calibration saved"
        elif key == "advance":
            if self.step == 7:
                self.store.put(self.profile, "bounds", self.bounds)
                self.go("home")
            else:
                self.step += 1
                self.capture_corner = False
                self.context.navigation.reset()
        elif key == "corner" and self.snapshot is not None:
            self.capture_corner = True
            self.corner_since = self.snapshot.time
        elif key in {"up", "down"}:
            self.scroll = max(0, min(29, self.scroll + (1 if key == "down" else -1)))
        elif key == "profile_page":
            self.scroll += 1
        elif key.startswith("profile:"):
            self.profile = key.partition(":")[2]
            self.load_preferences()
            self.go("home")
        elif key == "new":
            self.nickname = ""
            self.go("keyboard")
        elif key.startswith("char:") and len(self.nickname) < 12:
            self.nickname += key[-1]
        elif key == "erase":
            self.nickname = self.nickname[:-1]
        elif key == "save_name" and self.nickname:
            self.store.add_profile(self.nickname)
            self.dispatch("profile:" + self.nickname)
        elif key in {"confirm", "card"} or key.startswith("theme:"):
            self.go("playground")
            self.message = (key.partition(":")[2] if ":" in key else
                            "Confirmed" if key == "confirm" else self.game.title)
        else:
            options = {"difficulty": (1, 2, 3), "duration": (15, 30, 60),
                       "selection": ("pinch", "dwell"), "quality": ("Low", "Balanced", "High"),
                       "mirror": (True, False), "adaptive": (True, False),
                       "sensitivity": ("Normal", "Wide", "Tight")}
            if key in options:
                values = options[key]
                value = values[(values.index(getattr(self, key)) + 1) % len(values)]
                setattr(self, key, value)
                self.store.put(self.profile, key, value)
                self.context.navigation.reset()

    def start_round(self, joined, *, runner_retry=False):
        self.round = Round(self.game, joined[:self.count],
                           self.duration_override or self.duration,
                           self.difficulty, self.seed)
        if self.round.pulse:
            self.round.pulse.low_impact = self.pulse_low
            self.round.pulse.duration = self.duration_override or self.pulse_length
        if runner_retry:
            self.round.countdown = 0
        else:
            self.round_tracks = {player: player for player in self.round.participants}
            self.round_centers = {}
            self.bystanders = set()
            if self.snapshot is not None:
                self.round_centers = {p.ident: p.center for p in self.snapshot.players
                                      if p.ident in self.round_tracks}
        self.session = uuid4().hex
        self.go("game")

    def finish_pulse(self):
        pulse = self.round.pulse
        self.round.done = True
        self.round.scores[self.round.active[0]] = pulse.score
        self.go("results")
        self.store.save_fitness(self.session, self.profile, pulse.summary(), self.round.scores)

    def track_round_players(self, snap):
        """Keep round player IDs stable when the camera assigns a new track ID."""
        people = {p.ident: p for p in snap.players}
        available = people.keys() - self.round_tracks.values()
        if self.count == 1:
            if self.round_tracks.values() & people.keys():
                self.bystanders.update(available)
            available -= self.bystanders
            foreground = max(available, key=lambda track: shoulder_span(people[track]),
                             default=None)
            available.intersection_update((foreground,))
        candidates = sorted(
            (dist(center, people[track].center), player, track)
            for player, center in self.round_centers.items()
            if self.round_tracks[player] not in people
            for track in available
        )
        for _, player, track in candidates:
            if self.round_tracks[player] in people or track not in available:
                continue
            self.round_tracks[player] = track
            available.remove(track)
            self.context.gameplay.reset()
        players = []
        for player, track in self.round_tracks.items():
            if track in people:
                self.round_centers[player] = people[track].center
                players.append(replace(people[track], ident=player))
        return replace(snap, players=tuple(players))

    def update(self, snap, dt):
        self.snapshot = snap
        try:
            self._update(snap, dt)
        except sqlite3.Error as exc:
            self.message = f"Local storage error · {exc}"

    def _update(self, snap, dt):
        if self.scene == "pause" and self.round and self.round.pulse:
            self.round.pulse.total += dt
        if self.scene == "results":
            self.results_elapsed += dt
            if (self.round.runner is not None
                    and self.results_elapsed >= self.RUNNER_RESTART_SECONDS - 1e-9):
                self.dispatch("retry")
                return
        if self.scene == "auto_calibration" and self.auto_calibration.bounds is None:
            self.auto_calibration.update(snap)
            return
        if self.scene == "game":
            snap = self.snapshot = self.track_round_players(snap)
            visible = {p.ident for p in snap.players}
            if self.round.pulse:
                player = next(iter(snap.players), None)
                actions = self.context.gameplay.update(snap, self.round.active, (), pose_pause=True)
                if self.round.pulse.elapsed > 0 and any(a.name == "PAUSE" for a in actions):
                    self.go("pause")
                    return
                self.round.pulse.update(snap.time, player, dt)
                if self.round.pulse.done:
                    self.finish_pulse()
                return
            if not set(self.round.active).issubset(visible):
                self.context.gameplay.reset()
                return
            actions = self.context.gameplay.update(snap, self.round.active, self.game.actions)
            if any(a.name == "PAUSE" for a in actions):
                self.go("pause")
                return
            runner = self.round.runner
            if runner is not None and self.round.countdown == 0:
                player = next(p for p in snap.players if p.ident in self.round.active)
                runner.hand_guide = runner_hand_guide(
                    player, runner.hand_guide, runner.finished_gesture, now=snap.time)
                if runner.hand_guide is None:
                    return
                if runner.hand_guide.command:
                    actions.append(Action(runner.hand_guide.command, player.ident))
            self.round.update(dt, actions, visible)
            if self.round.done:
                self.go("results")
                self.store.save_round(self.session, self.profile, self.game.key, self.round.scores)
            return
        if self.scene == "lobby":
            ready = {}
            players = snap.players
            if self.count == 1 and players:
                players = (max(players, key=shoulder_span),)
                snap = replace(snap, players=players)
            for p in players:
                if self.game.key == "pulse" and not full_body(p):
                    continue
                raised_hand = any(h.index[1] < p.head[1] - .025 for h in p.hands)
                if self.game.key == "pulse":
                    raised_hand |= any(p.body[i][1] < p.head[1] for i in (15, 16))
                if raised_hand:
                    ready[p.ident] = self.lobby_ready.get(p.ident, snap.time)
            self.lobby_ready = ready
            joined = [i for i, start in ready.items() if snap.time - start >= .70]
            if len(joined) >= self.count:
                self.start_round(joined)
                return
        if self.capture_corner and snap.time - self.corner_since >= 2.5:
            p = next((p for p in snap.players if p.hands), None)
            if p:
                self.corners.append(tuple(max(0, min(1, v)) for v in p.hands[0].index))
                if len(self.corners) == 2:
                    (x1, y1), (x2, y2) = self.corners
                    if x2 - x1 >= .22 and y2 - y1 >= .22:
                        self.bounds = [x1, y1, x2, y2]
                        self.message = "Pointing range measured"
                    else:
                        self.message = "Corners too close. Try again."
                    self.corners.clear()
            self.capture_corner = False
        self.hover, self.cursor = None, None
        bounds = self.auto_calibration.bounds if self.scene == "auto_calibration" else self.bounds
        for action in self.context.navigation.update(snap, self.hit, bounds, self.selection,
                {"Normal": .50, "Wide": .62, "Tight": .43}[self.sensitivity],
                scroll=self.scene == "playground", browse=self.scene in {"home", "playground"}):
            if action.name == "POINT":
                self.cursor, self.hover = action.point, self.hit(action.point)
            elif action.name == "SELECT":
                key = self.hit(action.point)
                if key:
                    self.dispatch(key)
                    break
            elif action.name == "SCROLL" and self.scene == "playground":
                self.scroll = max(0, min(29, self.scroll + action.amount * 26))
            elif action.name.startswith("BROWSE") and self.scene in {"home", "playground"}:
                self.dispatch("next" if action.name.endswith("RIGHT") else "prev")
