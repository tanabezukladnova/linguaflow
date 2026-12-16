from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Collection, Language, User, Word
from app.schemas import CollectionCreate, CollectionResponse, CollectionUpdate
from app.security import get_current_user, require_csrf_header


def prevent_caching(response: Response):
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/collections",
    tags=["Collections"],
    dependencies=[Depends(prevent_caching)],
    responses={
        401: {"description": "Authentication required"},
        503: {"description": "Database unavailable"}
    }
)

CollectionId = Annotated[int, Path(gt=0)]
Database = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
NOT_FOUND = {404: {"description": "Collection or language not found"}}
WRITE_RESPONSES = {
    **NOT_FOUND,
    403: {"description": "CSRF protection header required"},
    409: {"description": "Collection with this name already exists for this language"}
}


def get_owned_collection(db: Session, collection_id: int, user_id: int, *, lock=False) -> Collection:
    query = select(Collection).where(
        Collection.id == collection_id,
        Collection.user_id == user_id
    )
    if lock:
        query = query.with_for_update()
    collection = db.scalar(query)
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    return collection


def check_language(db: Session, language_id: int):
    if db.get(Language, language_id) is None:
        raise HTTPException(status_code=404, detail="Language not found")


def save_collection(db: Session, collection: Collection) -> Collection:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Collection with this name already exists for this language"
        ) from exc
    db.refresh(collection)
    return collection


@router.get("", response_model=list[CollectionResponse])
def list_collections(
    db: Database,
    user: CurrentUser,
    language_id: Annotated[int | None, Query(gt=0)] = None
):
    query = select(Collection).where(Collection.user_id == user.id)
    if language_id is not None:
        query = query.where(Collection.language_id == language_id)
    return db.scalars(query.order_by(Collection.created_at.desc(), Collection.id.desc())).all()


@router.get("/{collection_id}", response_model=CollectionResponse, responses=NOT_FOUND)
def read_collection(collection_id: CollectionId, db: Database, user: CurrentUser):
    return get_owned_collection(db, collection_id, user.id)


@router.post(
    "", response_model=CollectionResponse, status_code=201,
    dependencies=[Depends(require_csrf_header)], responses=WRITE_RESPONSES
)
def create_collection(data: CollectionCreate, db: Database, user: CurrentUser):
    check_language(db, data.language_id)
    collection = Collection(user_id=user.id, **data.model_dump())
    db.add(collection)
    return save_collection(db, collection)


@router.put(
    "/{collection_id}", response_model=CollectionResponse,
    dependencies=[Depends(require_csrf_header)], responses=WRITE_RESPONSES
)
def update_collection(
    collection_id: CollectionId, data: CollectionUpdate, db: Database, user: CurrentUser
):
    collection = get_owned_collection(db, collection_id, user.id, lock=True)
    check_language(db, data.language_id)
    if collection.language_id != data.language_id:
        has_words = db.scalar(select(Word.id).where(Word.collection_id == collection_id).limit(1))
        if has_words is not None:
            raise HTTPException(409, "Нельзя изменить язык непустой коллекции")
    for field, value in data.model_dump().items():
        setattr(collection, field, value)
    return save_collection(db, collection)


@router.delete(
    "/{collection_id}", status_code=204,
    dependencies=[Depends(require_csrf_header)],
    responses={**NOT_FOUND, 403: {"description": "CSRF protection header required"}}
)
def delete_collection(collection_id: CollectionId, db: Database, user: CurrentUser):
    collection = get_owned_collection(db, collection_id, user.id)
    db.delete(collection)
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
