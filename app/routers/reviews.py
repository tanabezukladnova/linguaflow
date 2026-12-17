from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response
)

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db

from app.models import (
    User,
    Word,
    WordProgress,
    ReviewHistory,
    Collection,
    Language
)

from app.schemas import (
    WordResponse,
    ReviewCardResponse,
    ReviewAnswer,
    ReviewResult
)

from app.security import (
    get_current_user,
    require_csrf_header
)

from app.repetition import calculate_next_review

from app.routers.collections import get_owned_collection


router = APIRouter(
    prefix="/api/review",
    tags=["Reviews"]
)


# слова для повторения
@router.get(
    "",
    response_model=list[ReviewCardResponse]
)
def get_review_words(
    response: Response,
    collection_id: int | None = Query(
        default=None,
        gt=0
    ),
    limit: int = Query(
        default=20,
        ge=1,
        le=100
    ),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    if collection_id is not None:

        get_owned_collection(
            collection_id,
            user.id,
            db
        )

    now = datetime.now(timezone.utc)

    query = (
        select(
            Word,
            WordProgress.next_review,
            Collection.name,
            Language.name
        )
        .join(
            WordProgress,
            WordProgress.word_id == Word.id
        )
        .join(
            Collection,
            Word.collection_id == Collection.id
        )
        .join(
            Language,
            Collection.language_id == Language.id
        )
        .where(
            Collection.user_id == user.id,
            WordProgress.next_review <= now
        )
    )

    if collection_id is not None:

        query = query.where(
            Word.collection_id == collection_id
        )

    query = query.order_by(
        WordProgress.next_review,
        Word.id
    ).limit(limit)

    rows = db.execute(query).all()

    cards = []

    for word, next_review, collection_name, language_name in rows:

        card = ReviewCardResponse(
            word=WordResponse.model_validate(word),
            collection_name=collection_name,
            language_name=language_name,
            next_review=next_review
        )

        cards.append(card)

    response.headers["Cache-Control"] = "no-store"

    return cards

@router.post(
    "/{word_id}",
    response_model=ReviewResult,
    dependencies=[Depends(require_csrf_header)]
)
def submit_review(
    word_id: int,
    data: ReviewAnswer,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user)
):

    progress = db.scalar(
        select(WordProgress)
        .join(
            Word,
            WordProgress.word_id == Word.id
        )
        .join(
            Collection,
            Word.collection_id == Collection.id
        )
        .where(
            WordProgress.word_id == word_id,
            Collection.user_id == user.id
        )
        .with_for_update(of=WordProgress)
    )

    if progress is None:

        raise HTTPException(
            status_code=404,
            detail="Слово не найдено"
        )

    now = datetime.now(timezone.utc)

    if progress.next_review > now:

        raise HTTPException(
            status_code=409,
            detail="Слово пока не готово к повторению"
        )

    new_interval, next_review = calculate_next_review(
        progress.interval_days,
        data.is_correct,
        now
    )

    progress.repetition_count += 1

    progress.interval_days = new_interval

    progress.next_review = next_review

    progress.last_review = now

    history = ReviewHistory(
        word_id=word_id,
        is_correct=data.is_correct,
        reviewed_at=now
    )

    db.add(history)

    result = ReviewResult(
        word_id=word_id,
        is_correct=data.is_correct,
        repetition_count=progress.repetition_count,
        interval_days=new_interval,
        next_review=next_review,
        last_review=now
    )

    try:

        db.commit()

    except SQLAlchemyError:

        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Не удалось сохранить повторение"
        )

    return result

