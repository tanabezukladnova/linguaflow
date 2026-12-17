from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.csv_import import CSVImportError, MAX_CSV_SIZE, parse_words_csv
from app.models import Collection, Word, WordProgress
from app.routers.collections import CurrentUser, Database, get_owned_collection, prevent_caching
from app.schemas import WordCreate, WordImportResponse, WordResponse, WordUpdate
from app.security import require_csrf_header


router = APIRouter(prefix="/api", tags=["Words"], dependencies=[Depends(prevent_caching)])
write_access = [Depends(require_csrf_header)]


def owned_word(word_id: int, user: CurrentUser, db: Database):
    word = db.scalar(select(Word).join(Word.collection).where(
        Word.id == word_id, Collection.user_id == user.id
    ))
    if word is None:
        raise HTTPException(404, "Слово не найдено")
    return word


OwnedWord = Annotated[Word, Depends(owned_word)]


def save(db, word):
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if getattr(exc.orig, "pgcode", None) == "23505":
            raise HTTPException(409, "Такое слово уже есть в коллекции") from exc
        raise
    db.refresh(word)
    return word


@router.get("/collections/{collection_id}/words", response_model=list[WordResponse])
def list_words(collection_id: int, user: CurrentUser, db: Database,
               q: Annotated[str | None, Query(max_length=255)] = None):
    get_owned_collection(db, collection_id, user.id)
    query = select(Word).where(Word.collection_id == collection_id)
    search = (q or "").strip()
    if search:
        query = query.where(or_(
            Word.original.icontains(search, autoescape=True),
            Word.translation.icontains(search, autoescape=True)
        ))
    return db.scalars(query.order_by(Word.created_at.desc(), Word.id.desc())).all()


@router.post("/collections/{collection_id}/words", status_code=201,
             response_model=WordResponse, dependencies=write_access)
def create_word(collection_id: int, data: WordCreate, user: CurrentUser, db: Database):
    collection = get_owned_collection(db, collection_id, user.id, lock=True)
    word = Word(collection=collection, progress=WordProgress(), **data.model_dump())
    db.add(word)
    return save(db, word)


@router.get("/words/{word_id}", response_model=WordResponse)
def read_word(word: OwnedWord):
    return word


@router.put("/words/{word_id}", response_model=WordResponse, dependencies=write_access)
def update_word(data: WordUpdate, word: OwnedWord, db: Database):
    word.original = data.original
    word.translation = data.translation
    word.example = data.example
    return save(db, word)


@router.delete("/words/{word_id}", status_code=204, dependencies=write_access)
def delete_word(word: OwnedWord, db: Database):
    db.delete(word)
    db.commit()
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post(
    "/collections/{collection_id}/import",
    response_model=WordImportResponse,
    dependencies=write_access,
    responses={
        400: {"description": "Ожидается файл .csv"},
        401: {"description": "Требуется вход в аккаунт"},
        403: {"description": "Требуется заголовок X-CSRF-Protection"},
        404: {"description": "Коллекция недоступна"},
        413: {"description": "Файл больше 1 МБ"},
        422: {"description": "Некорректный CSV"},
        500: {"description": "Ошибка сохранения импорта"},
    },
)
def import_words(
    collection_id: int,
    file: Annotated[UploadFile, File(description="CSV в кодировке UTF-8, до 1 МБ и 1000 слов")],
    user: CurrentUser,
    db: Database,
):
    get_owned_collection(db, collection_id, user.id, lock=True)

    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Необходимо загрузить CSV-файл")
    content = file.file.read(MAX_CSV_SIZE + 1)
    if len(content) > MAX_CSV_SIZE:
        raise HTTPException(413, "Максимальный размер файла — 1 МБ")

    try:
        words = parse_words_csv(content)
    except CSVImportError as error:
        raise HTTPException(422, str(error)) from error

    statement = (
        insert(Word)
        .values([{"collection_id": collection_id, **word.model_dump()} for word in words])
        .on_conflict_do_nothing(index_elements=[Word.collection_id, Word.original, Word.translation])
        .returning(Word.id)
    )
    try:
        word_ids = db.scalars(statement).all()
        db.add_all(WordProgress(word_id=word_id) for word_id in word_ids)
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(500, "Не удалось сохранить слова") from error

    return WordImportResponse(total=len(words), added=len(word_ids), skipped=len(words) - len(word_ids))
