import pytest

from visionplay.camera import fit_frame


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
