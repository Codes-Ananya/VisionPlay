import pytest

from visionplay.gestures import Navigation
from visionplay.tracking import Hand, Person, Tracker


def hand(x, ratio, span=.08, side="right"):
    return Hand((x, .5), (x + ratio * span * 9 / 16, .5),
                (x, .66), (x, .66 - span), side=side)


def target(point):
    if .30 <= point[0] <= .40:
        return "first"
    if .425 <= point[0] <= .50:
        return "second"
    return None


def driver():
    nav = Navigation()
    tracker = Tracker(smoothing=.65)

    def update(now, *hands):
        people = [Person((.5, .6), (.5, .4), ((.4, .5), (.6, .5)), hands)]
        return nav.update(tracker.update(now, people), target, (0, 0, 1, 1), "pinch",
                          scroll=False, browse=False)

    return nav, update


@pytest.mark.parametrize("span", [.025, .12])
def test_pinch_keeps_target_through_small_drift_and_bounces(span):
    nav, update = driver()
    update(.00, hand(.392, 1.05, span))
    update(.05, hand(.410, .30, span))
    actions = update(.14, hand(.416, .57, span))
    assert target(actions[0].point) == "first"
    assert nav.progress == 1
    assert len(update(.19, hand(.416, .85, span))) == 1
    assert len(update(.19, hand(.416, .85, span))) == 1
    assert len(update(.24, hand(.416, .47, span))) == 1
    assert len(update(.29, hand(.416, .85, span))) == 1
    actions = update(.34, hand(.416, .85, span))
    assert [(a.name, target(a.point)) for a in actions] == [("POINT", None), ("SELECT", "first")]
    assert len(update(.39, hand(.416, .85, span))) == 1


def test_pinch_release_on_different_control_cancels():
    _, update = driver()
    update(.00, hand(.39, 1.05))
    update(.05, hand(.39, .30))
    update(.14, hand(.45, .30))
    update(.19, hand(.45, .85))
    assert [a.name for a in update(.24, hand(.45, .85))] == ["POINT"]


def test_a_second_hand_does_not_steal_a_pinch_and_loss_cancels():
    _, update = driver()
    left = hand(.35, .30, side="left")
    right = hand(.45, 1.0)
    update(.00, hand(.35, 1.0, side="left"))
    update(.05, left)
    assert target(update(.14, right, left)[0].point) == "first"
    assert target(update(.19, right)[0].point) == "second"
    assert [a.name for a in update(.24, right)] == ["POINT"]
