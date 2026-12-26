from types import SimpleNamespace

import pytest

from visionplay.camera import fit_frame, observations, request_live_capture_rate
from visionplay.tracking import Tracker


def test_camera_framing_preserves_edges_and_aspect_ratio():
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    frame = np.full((480, 640, 3), 80, dtype=np.uint8)
    frame[0] = 180
    frame[-1] = 220

    fitted = fit_frame(cv2, frame, 960, 540)

    assert fitted.shape == (540, 960, 3)
    assert (fitted[:, 120:840, 0] >= 80).all()
    assert fitted[0, 480, 0] == 180
    assert fitted[-1, 480, 0] == 220
    assert (fitted[:, :120] == (20, 15, 12)).all()
    assert (fitted[:, 840:] == (20, 15, 12)).all()


def test_camera_keeps_faster_native_mode_if_rate_request_would_slow_it_down():
    requests = []
    rates = iter((30, 15))

    def set_property(prop, value):
        requests.append((prop, value))
        return True

    cv = SimpleNamespace(CAP_PROP_BUFFERSIZE=1, CAP_PROP_FPS=2)
    capture = SimpleNamespace(set=set_property, get=lambda prop: next(rates))
    assert request_live_capture_rate(cv, capture)
    assert requests == [(1, 1), (2, 60), (2, 30)]


@pytest.mark.parametrize("hand_positions", [(), (.3, .7)])
def test_waist_up_pose_is_tracked_before_hands_are_detected(hand_positions):
    landmarks = [SimpleNamespace(x=.5, y=1.5, visibility=0) for _ in range(33)]
    landmarks[0] = SimpleNamespace(x=.5, y=.25, visibility=.90)
    landmarks[11] = SimpleNamespace(x=.41, y=.45, visibility=.48)
    landmarks[12] = SimpleNamespace(x=.59, y=.45, visibility=.50)
    landmarks[15] = SimpleNamespace(x=.3, y=.60, visibility=.49)
    landmarks[16] = SimpleNamespace(x=.7, y=.60, visibility=.49)
    poses = SimpleNamespace(pose_landmarks=[landmarks])
    hands = SimpleNamespace(hand_landmarks=[
        [SimpleNamespace(x=x, y=.60) for _ in range(21)] for x in hand_positions
    ])

    player, = Tracker().update(0, observations(poses, hands)).players

    assert player.center == pytest.approx((.5, .658))
    assert len(player.hands) == len(hand_positions)
