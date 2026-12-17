from datetime import datetime, timedelta, timezone

import pytest

from app.repetition import calculate_next_review


@pytest.mark.parametrize(("interval", "correct", "days", "minutes"), [
    (0, True, 1, 0),
    (1, True, 3, 0),
    (3, True, 6, 0),
    (200, True, 365, 0),
    (6, False, 0, 10),
])
def test_next_review(interval, correct, days, minutes):
    now = datetime(2026, 12, 17, tzinfo=timezone.utc)
    assert calculate_next_review(interval, correct, now) == (
        days, now + timedelta(days=days, minutes=minutes)
    )

from datetime import datetime, timedelta, timezone

import pytest

from app.repetition import calculate_next_review


@pytest.mark.parametrize(
    "old_interval, is_correct, expected_interval, expected_delay",
    [
        (0, True, 1, timedelta(days=1)),
        (1, True, 2, timedelta(days=2)),
        (2, True, 4, timedelta(days=4)),
        (32, True, 60, timedelta(days=60)),
        (8, False, 0, timedelta(minutes=10))
    ]
)
def test_calculate_next_review(
    old_interval,
    is_correct,
    expected_interval,
    expected_delay
):

    now = datetime(
        2026, 12, 17,
        tzinfo=timezone.utc
    )

    interval, next_review = calculate_next_review(
        old_interval,
        is_correct,
        now
    )

    assert interval == expected_interval

    assert next_review == now + expected_delay