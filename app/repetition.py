from datetime import datetime, timedelta


MAX_INTERVAL_DAYS = 60

RETRY_MINUTES = 10


def calculate_next_review(
    interval_days: int,
    is_correct: bool,
    now: datetime
) -> tuple[int, datetime]:

    if is_correct:

        new_interval = min(
            max(1, interval_days * 2),
            MAX_INTERVAL_DAYS
        )

        next_review = now + timedelta(
            days=new_interval
        )

    else:

        new_interval = 0

        next_review = now + timedelta(
            minutes=RETRY_MINUTES
        )

    return new_interval, next_review