import pytest

from visionplay.console import Console
from visionplay.simulation import person
from visionplay.storage import Store
from visionplay.tracking import Tracker


def test_auto_calibration_measures_raw_range_and_saves_only_on_confirmation():
    store = Store(":memory:")
    previous = [.1, .1, .9, .9]
    store.put("Guest", "bounds", previous)
    console = Console(store)
    console.dispatch("calibration")
    assert any(control.key == "auto_calibration" for control in console.controls())
    console.dispatch("auto_calibration")
    tracker = Tracker(smoothing=1)

    def hold(start, point):
        for i in range(9):
            now = start + i * .1
            console.update(tracker.update(now, [person(index=point)]), .1)

    hold(0, (.53, .48))
    hold(1, (.3, .24))
    hold(2, (.55, .56))
    assert console.auto_calibration.bounds is None
    hold(3, (.76, .74))
    assert console.auto_calibration.bounds == pytest.approx([.3, .24, .76, .74])
    assert console.bounds == previous
    assert store.get("Guest", "bounds", None) == previous

    console.dispatch("save_auto_calibration")
    assert console.scene == "home"
    assert store.get("Guest", "bounds", None) == pytest.approx([.3, .24, .76, .74])


def test_capture_needs_fresh_frames_and_restarts_a_hold_after_tracking_loss():
    console = Console(Store(":memory:"))
    console.dispatch("auto_calibration")
    tracker = Tracker(smoothing=1)
    observation = person(index=(.5, .5))
    first = tracker.update(0, [observation])
    for _ in range(30):
        console.update(first, .03)
    assert console.auto_calibration.progress == 0
    for now in (.1, .2, .3, .4, .5):
        console.update(tracker.update(now, [observation]), .1)
    assert console.auto_calibration.progress > .5
    console.update(tracker.update(.6, []), .1)
    console.update(tracker.update(.7, [observation]), .1)
    assert console.auto_calibration.progress == 0
    assert not console.auto_calibration.points
    console.dispatch("calibration")
    assert console.auto_calibration is None
    assert console.bounds == [0, 0, 1, 1]
