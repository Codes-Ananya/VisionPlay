"""OpenCV capture and MediaPipe inference behind a latest-frame source."""
import logging
from concurrent.futures import ThreadPoolExecutor
from math import dist, hypot
from pathlib import Path
from sys import platform
from threading import Condition, Event, Thread
from time import monotonic

from .tracking import Hand, Person

PRESETS = {"Low": (640, 360, 12), "Balanced": (800, 450, 18), "High": (1280, 720, 24)}
RUNNER_FRAME_SIZE = (576, 324)


def request_live_capture_rate(cv2, capture):
    capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    current = capture.get(cv2.CAP_PROP_FPS)
    if 59 <= current:
        return False
    if capture.set(cv2.CAP_PROP_FPS, 60):
        negotiated = capture.get(cv2.CAP_PROP_FPS)
        if 0 < negotiated < current:
            capture.set(cv2.CAP_PROP_FPS, current)
        return True
    return current < 29 and capture.set(cv2.CAP_PROP_FPS, 30)


def fit_frame(cv2, frame, width, height):
    """Preserve the full camera view on the same canvas used for tracking."""
    source_height, source_width = frame.shape[:2]
    if (source_width, source_height) == (width, height):
        return frame
    factor = min(width / source_width, height / source_height)
    fitted = max(1, round(source_width * factor)), max(1, round(source_height * factor))
    interpolation = cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR
    resized = cv2.resize(frame, fitted, interpolation=interpolation)
    spare_x, spare_y = width - fitted[0], height - fitted[1]
    if spare_x or spare_y:
        resized = cv2.copyMakeBorder(resized, spare_y // 2, spare_y - spare_y // 2,
                                     spare_x // 2, spare_x - spare_x // 2,
                                     cv2.BORDER_CONSTANT, value=(20, 15, 12))
    return resized


class Camera:
    def __init__(self, source, models, quality, mirror=True):
        self.status = "Starting vision"
        self.latest = None
        self.settings = quality, mirror
        self.runner_mode = False
        self.pulse_mode = False
        self.live_frames = None
        self.stop = Event()
        self.worker = Thread(target=self.run, args=(source, Path(models)),
                             daemon=True)
        self.worker.start()

    def close(self):
        self.stop.set()
        self.worker.join(timeout=3)

    @property
    def capture_fps(self):
        stream = self.live_frames
        return stream.fps if stream is not None else None

    def run(self, source, models):
        try:
            import cv2
            import mediapipe as mp

            cv2.setNumThreads(1)

            api = mp.tasks.vision
            pose_options = api.PoseLandmarkerOptions(
                mp.tasks.BaseOptions(model_asset_path=str(models / "pose.task")),
                running_mode=api.RunningMode.VIDEO, num_poses=2)
            hand_options = api.HandLandmarkerOptions(
                mp.tasks.BaseOptions(model_asset_path=str(models / "hand.task")),
                running_mode=api.RunningMode.VIDEO, num_hands=4)
            runner_hand_options = api.HandLandmarkerOptions(
                hand_options.base_options, running_mode=api.RunningMode.VIDEO, num_hands=2)
            with (api.PoseLandmarker.create_from_options(pose_options) as poses,
                  api.HandLandmarker.create_from_options(hand_options) as hands,
                  api.HandLandmarker.create_from_options(runner_hand_options) as runner_hands):
                self.capture(cv2, mp, source, poses, hands, runner_hands)
        except Exception as exc:
            logging.exception("Vision worker stopped")
            self.status = f"Vision unavailable · {type(exc).__name__}"
            self.latest = None

    def capture(self, cv2, mp, source, poses, hands, runner_hands):
        recorded = isinstance(source, str) and source != "auto"
        backends = (cv2.CAP_DSHOW, cv2.CAP_MSMF) if platform == "win32" and not recorded else (
            cv2.CAP_ANY,)
        # Remember the last working device and backend for reconnects.
        preferred = None
        while not self.stop.is_set():
            candidates = range(4) if source == "auto" else (source,)
            attempts = [(candidate, backend) for backend in backends for candidate in candidates]
            if preferred is not None:
                attempts.remove(preferred)
                attempts.insert(0, preferred)
            self.status = "Opening video" if recorded else "Opening camera"
            for candidate, backend in attempts:
                if self.stop.is_set():
                    return
                received = self.open_source(cv2, mp, candidate, backend, poses, hands,
                                            runner_hands, recorded)
                if received:
                    if recorded:
                        return
                    preferred = candidate, backend
                    break
                if recorded:
                    self.status = "Camera or video unavailable"
                    return
            else:
                self.status = "Camera or video unavailable"
            if recorded:
                return
            self.stop.wait(2)

    def open_source(self, cv2, mp, candidate, backend, poses, hands, runner_hands, recorded):
        for tune in (True, False):
            capture = cv2.VideoCapture(candidate, backend)
            try:
                if not capture.isOpened():
                    return False
                tuned = tune and not recorded and request_live_capture_rate(cv2, capture)
                received = self.read_frames(cv2, mp, capture, poses, hands,
                                            runner_hands, recorded)
                if received or not tuned or self.stop.is_set():
                    return received
            finally:
                capture.release()
        return False

    def read_frames(self, cv2, mp, capture, poses, hands, runner_hands, recorded):
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="runner-pose") as executor:
            pose_stream = PoseStream(poses, executor)
            if recorded:
                def read():
                    ok, frame = capture.read()
                    return ok, frame, monotonic()

                return self.process_frames(cv2, mp, read, pose_stream, hands, runner_hands,
                                           recorded, capture.get(cv2.CAP_PROP_FPS))
            try:
                with LiveFrames(capture, self.stop) as stream:
                    self.live_frames = stream
                    return self.process_frames(cv2, mp, stream.read, pose_stream, hands,
                                               runner_hands, recorded)
            finally:
                self.live_frames = None

    def process_frames(self, cv2, mp, read, pose_stream, hands, runner_hands, recorded,
                       video_rate=None):
        received = False
        pulse_hands = None
        pulse_hand_stamp = float("-inf")
        pulse_hand_format = None
        while not self.stop.is_set():
            started = monotonic()
            ok, frame, captured = read()
            if not ok:
                self.latest = None
                self.status = "Video ended" if recorded else "Camera disconnected"
                break
            received = True
            quality, mirror = self.settings
            width, height, rate = PRESETS[quality]
            fast = self.runner_mode and not recorded
            fitness = getattr(self, "pulse_mode", False) and not recorded
            if fast:
                width, height = RUNNER_FRAME_SIZE
            elif fitness:
                width, height = 640, 360
            resized = fit_frame(cv2, frame, width, height)
            if mirror:
                resized = cv2.flip(resized, 1)
            rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            stamp = int(captured * 1000)
            pose_format = width, height, mirror
            pose_stream.request(image, stamp, captured, pose_format, fast)
            if fitness:
                # For Pulse Rush the wrist pose is sufficient for gameplay.
                # Refresh optional finger detail less often than the skeleton.
                if captured - pulse_hand_stamp >= .055 or pulse_hand_format != pose_format:
                    pulse_hands = runner_hands.detect_for_video(image, stamp)
                    pulse_hand_stamp, pulse_hand_format = captured, pose_format
                hand_result = pulse_hands
            else:
                hand_model = runner_hands if fast else hands
                hand_result = hand_model.detect_for_video(image, stamp)
            people = observations(pose_stream.latest(captured, pose_format), hand_result, fast=fast)
            elapsed = monotonic() - captured
            self.latest = captured, rgb, people, elapsed
            self.status = "Video replay" if recorded else "Camera connected"
            if not fast and not fitness:
                self.stop.wait(max(0, 1 / max(1, video_rate or rate) - (monotonic() - started)))
        return received


class LiveFrames:
    """Drain the camera continuously and retain only its most recent frame."""

    def __init__(self, capture, stop):
        self.capture, self.stop = capture, stop
        self.changed = Condition()
        self.closed = Event()
        self.latest = None
        self.fps = None
        self.worker = Thread(target=self.capture_frames, name="visionplay-capture", daemon=True)

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *exc):
        self.closed.set()
        self.worker.join()

    def capture_frames(self):
        previous = None
        frame_interval = None
        try:
            while not self.closed.is_set() and not self.stop.is_set():
                ok, frame = self.capture.read()
                captured = monotonic()
                if ok and previous is not None and captured > previous:
                    interval = captured - previous
                    frame_interval = (interval if frame_interval is None
                                      else .9 * frame_interval + .1 * interval)
                    self.fps = 1 / frame_interval
                previous = captured
                with self.changed:
                    if ok:
                        self.latest = ok, frame, captured
                    else:
                        break
                    self.changed.notify()
        finally:
            with self.changed:
                self.closed.set()
                self.changed.notify_all()

    def read(self):
        with self.changed:
            while self.latest is None and not self.closed.is_set() and not self.stop.is_set():
                self.changed.wait(.05)
            frame, self.latest = self.latest, None
            return frame if frame is not None else (False, None, monotonic())


class PoseStream:
    """Refresh the runner's torso reference without blocking hand inference."""

    def __init__(self, model, executor):
        self.model, self.executor = model, executor
        self.result = None
        self.result_time = self.last_request = float("-inf")
        self.result_format = None
        self.pending = None

    def collect(self, *, wait=False):
        if self.pending is not None:
            future, captured, pose_format = self.pending
            if wait or future.done():
                self.result = future.result()
                self.result_time, self.result_format = captured, pose_format
                self.pending = None

    def request(self, image, stamp, captured, pose_format, fast):
        self.collect(wait=not fast)
        if not fast:
            self.result = self.model.detect_for_video(image, stamp)
            self.result_time, self.result_format = captured, pose_format
        elif self.pending is None and captured - self.last_request >= .08:
            future = self.executor.submit(self.model.detect_for_video, image, stamp)
            self.pending = future, captured, pose_format
            self.last_request = captured

    def latest(self, captured, pose_format):
        self.collect()
        if pose_format == self.result_format and captured - self.result_time <= .30:
            return self.result
        return None


def observations(poses, hands, *, fast=False):
    def xy(point):
        return point.x, point.y

    people, wrists = [], []
    for landmarks in poses.pose_landmarks if poses is not None else ():
        head = landmarks[0]
        a, b = landmarks[11:13]
        c, d = landmarks[23:25]
        shoulder_x, shoulder_y = (a.x + b.x) / 2, (a.y + b.y) / 2
        if min(c.visibility, d.visibility) >= .55 and all(
                0 <= hip.x <= 1 and 0 <= hip.y <= 1 for hip in (c, d)):
            center = ((shoulder_x + (c.x + d.x) / 2) / 2,
                      (shoulder_y + (c.y + d.y) / 2) / 2)
        else:
            # Estimate the torso midpoint from the shoulders when the waist is
            # at the frame edge. Convert horizontal span to vertical units.
            span = hypot((a.x - b.x) * 16 / 9, a.y - b.y)
            center = shoulder_x, min(1, shoulder_y + span * .65)
        confidence = min(a.visibility, b.visibility)
        if confidence >= .40 and head.visibility >= .65 and all(
                0 <= point.x <= 1 and 0 <= point.y <= 1 for point in (head, a, b)):
            confidence = max(.55, confidence)
        people.append(Person(center, xy(head), (xy(a), xy(b)), (),
                             confidence, body=tuple(
                                 xy(point) if point.visibility >= .45 and
                                 0 <= point.x <= 1 and 0 <= point.y <= 1 else None
                                 for point in landmarks)))
        wrists.extend(((len(people) - 1, "left", xy(landmarks[15]), landmarks[15].visibility),
                       (len(people) - 1, "right", xy(landmarks[16]), landmarks[16].visibility)))
    wrist_confidence = .35 if fast else .45
    max_distance = .27 if fast else .17
    solo_fallback = fast and len(people) == 1 and people[0].confidence >= .55
    candidates = sorted(
        (visibility < wrist_confidence, dist(xy(points[0]), wrist), i, j)
        for i, points in enumerate(hands.hand_landmarks)
        for j, (_, _, wrist, visibility) in enumerate(wrists)
        if visibility >= wrist_confidence or solo_fallback
    )
    owned = [[] for _ in people]
    used_hands, used_wrists = set(), set()
    for low_confidence, distance, i, j in candidates:
        if distance >= (.34 if low_confidence else max_distance):
            continue
        if i in used_hands or j in used_wrists:
            continue
        owner, side, _, _ = wrists[j]
        landmarks = hands.hand_landmarks[i]
        owned[owner].append(Hand(xy(landmarks[8]), xy(landmarks[4]), xy(landmarks[0]),
                                 xy(landmarks[9]), side=side))
        used_hands.add(i)
        used_wrists.add(j)
    return tuple(
        Person(p.center, p.head, p.shoulders, tuple(h),
               max(.55, p.confidence) if h and p.confidence >= .40 else p.confidence,
               body=p.body)
        for p, h in zip(people, owned)
    )
