from datetime import datetime, timedelta, timezone, time

from fastapi import APIRouter, Depends, Query, Response

from sqlalchemy import select, func, or_, cast, Date
from sqlalchemy.orm import Session

from app.database import get_db

from app.models import (
    User,
    Collection,
    Language,
    Word,
    WordProgress,
    ReviewHistory
)

from app.schemas import (
    StatisticsSummary,
    CollectionStatistics,
    DailyStatistics,
    StatisticsResponse
)

from app.security import get_current_user


router = APIRouter(
    prefix="/api/statistics",
    tags=["Statistics"]
)


MASTERED_INTERVAL = 16


def calculate_percent(
    part: int,
    total: int
) -> float:

    if total == 0:
        return 0.0

    return round(
        part / total * 100,
        1
    )



def get_collection_statistics(
    user_id: int,
    db: Session,
    now: datetime
) -> list[CollectionStatistics]:

    query = (
        select(
            Collection.id.label("collection_id"),
            Collection.name,

            Language.name.label("language_name"),
            func.count(Word.id).label("total_words"),

            func.count(Word.id).filter(
                or_(
                    WordProgress.id.is_(None),
                    WordProgress.repetition_count == 0
                )
            ).label("new_words"),

            func.count(Word.id).filter(
                WordProgress.repetition_count > 0,
                WordProgress.interval_days >= MASTERED_INTERVAL
            ).label("mastered_words"),

            func.count(Word.id).filter(
                WordProgress.next_review <= now
            ).label("due_words")
        )

        .select_from(Collection)

        .join(
            Language,
            Collection.language_id == Language.id
        )

        .outerjoin(
            Word,
            Word.collection_id == Collection.id
        )

        .outerjoin(
            WordProgress,
            WordProgress.word_id == Word.id
        )

        .where(
            Collection.user_id == user_id
        )

        .group_by(
            Collection.id,
            Collection.name,
            Language.name
        )

        .order_by(Collection.id)
    )

    rows = db.execute(query).mappings().all()

    result = []

    for row in rows:

        learning_words = (
            row["total_words"]
            - row["new_words"]
            - row["mastered_words"]
        )

        mastered_percent = calculate_percent(
            row["mastered_words"],
            row["total_words"]
        )

        result.append(
            CollectionStatistics(
                **row,
                learning_words=learning_words,
                mastered_percent=mastered_percent
            )
        )

    return result


def review_query(user_id: int, *columns):

    return (
        select(*columns)

        .select_from(ReviewHistory)

        .join(
            Word,
            ReviewHistory.word_id == Word.id
        )

        .join(
            Collection,
            Word.collection_id == Collection.id
        )

        .where(
            Collection.user_id == user_id
        )
    )


def get_review_statistics(
    user_id: int,
    db: Session,
    now: datetime
):

    query = review_query(
        user_id,

        func.count(
            ReviewHistory.id
        ).label("total"),

        func.count(
            ReviewHistory.id
        ).filter(
            ReviewHistory.is_correct.is_(True)
        ).label("correct")
    ).where(
        ReviewHistory.reviewed_at <= now
    )

    row = db.execute(query).one()

    total = row.total

    correct = row.correct

    incorrect = total - correct

    accuracy = (
        calculate_percent(correct, total)
        if total > 0
        else None
    )

    return total, correct, incorrect, accuracy



#ежедневная статистика за последние N дней
def get_daily_statistics(
    user_id: int,
    days: int,
    db: Session,
    now: datetime
) -> list[DailyStatistics]:

    today = now.date()

    start_day = today - timedelta(
        days=days - 1
    )

    start = datetime.combine(
        start_day,
        time.min,
        tzinfo=timezone.utc
    )

    review_day = cast(
        func.timezone(
            "UTC",
            ReviewHistory.reviewed_at
        ),
        Date
    ).label("day")

    query = review_query(
        user_id,

        review_day,

        func.count(
            ReviewHistory.id
        ).label("total"),

        func.count(
            ReviewHistory.id
        ).filter(
            ReviewHistory.is_correct.is_(True)
        ).label("correct")
    )

    query = (
        query
        .where(
            ReviewHistory.reviewed_at >= start,
            ReviewHistory.reviewed_at <= now
        )
        .group_by(review_day)
        .order_by(review_day)
    )

    rows = db.execute(query).all()

    statistics = {
        row.day: row
        for row in rows
    }

    result = []

    for i in range(days):

        day = start_day + timedelta(days=i)

        row = statistics.get(day)

        total = row.total if row else 0

        correct = row.correct if row else 0

        result.append(
            DailyStatistics(
                day=day,
                total=total,
                correct=correct,
                incorrect=total - correct
            )
        )

    return result


@router.get(
    "",
    response_model=StatisticsResponse
)
def get_statistics(
    response: Response,
    days: int = Query(
        default=7,
        ge=1,
        le=30
    ),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    now = datetime.now(timezone.utc)

    collections = get_collection_statistics(
        user.id,
        db,
        now
    )

    total_reviews, correct, incorrect, accuracy = (
        get_review_statistics(
            user.id,
            db,
            now
        )
    )

    activity = get_daily_statistics(
        user.id,
        days,
        db,
        now
    )

    summary = StatisticsSummary(

        collection_count=len(collections),

        total_words=sum(
            item.total_words
            for item in collections
        ),

        new_words=sum(
            item.new_words
            for item in collections
        ),

        learning_words=sum(
            item.learning_words
            for item in collections
        ),

        mastered_words=sum(
            item.mastered_words
            for item in collections
        ),

        due_words=sum(
            item.due_words
            for item in collections
        ),

        total_reviews=total_reviews,

        correct_reviews=correct,

        incorrect_reviews=incorrect,

        accuracy_percent=accuracy
    )

    response.headers["Cache-Control"] = "no-store"

    return StatisticsResponse(
        summary=summary,
        collections=collections,
        activity=activity,
        days=days
    )


