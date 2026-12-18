from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response
)

from sqlalchemy import select, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db

from app.models import (
    User,
    Language,
    Collection,
    Word,
    ReviewHistory
)

from app.schemas import (
    LanguageCreate,
    LanguageUpdate,
    LanguageResponse,
    AdminUsersResponse,
    AdminStatisticsResponse
)

from app.security import (
    require_admin,
    require_csrf_header
)


router = APIRouter(
    prefix="/api/admin",

    tags=["Admin"],

    dependencies=[
        Depends(require_admin)
    ]
)


@router.get(
    "/users",
    response_model=AdminUsersResponse
)
def get_users(

    response: Response,

    q: str | None = Query(
        default=None,
        max_length=255
    ),

    limit: int = Query(
        default=20,
        ge=1,
        le=100
    ),

    offset: int = Query(
        default=0,
        ge=0
    ),

    db: Session = Depends(get_db)
):

    filters = []

    if q and q.strip():

        search = q.strip()

        filters.append(
            or_(
                User.username.icontains(
                    search,
                    autoescape=True
                ),

                User.email.icontains(
                    search,
                    autoescape=True
                )
            )
        )

    total = db.scalar(
        select(func.count(User.id))
        .where(*filters)
    )

    query = (
        select(User)

        .where(*filters)

        .order_by(User.id.desc())

        .limit(limit)

        .offset(offset)
    )

    users = db.scalars(query).all()

    response.headers["Cache-Control"] = "no-store"

    return {
        "items": users,
        "total": total,
        "limit": limit,
        "offset": offset
    }


#delete user
@router.delete(
    "/users/{user_id}",
    status_code=204,
    response_class=Response,
    dependencies=[
        Depends(require_csrf_header)
    ]
)
def delete_user(
    user_id: int,
    db: Session = Depends(get_db)
):

    user = db.scalar(
        select(User)

        .where(User.id == user_id)

        .with_for_update(of=User)
    )

    if user is None:

        raise HTTPException(
            status_code=404,
            detail="Пользователь не найден"
        )

    if user.role == "admin":

        raise HTTPException(
            status_code=409,
            detail="Нельзя удалить администратора"
        )

    db.delete(user)

    db.commit()

    return Response(status_code=204)


#crud for languages
def get_language(
    language_id: int,
    db: Session,
    lock: bool = False
):

    query = select(Language).where(
        Language.id == language_id
    )

    if lock:

        query = query.with_for_update(
            of=Language
        )

    language = db.scalar(query)

    if language is None:

        raise HTTPException(
            status_code=404,
            detail="Язык не найден"
        )

    return language


def save_language(db: Session):

    try:

        db.commit()

    except IntegrityError as error:

        db.rollback()

        code = getattr(
            error.orig,
            "pgcode",
            None
        )

        if code == "23505":

            raise HTTPException(
                status_code=409,
                detail="Язык с таким названием или кодом уже существует"
            )

        if code == "23503":

            raise HTTPException(
                status_code=409,
                detail="Нельзя удалить язык, который используется в коллекциях"
            )

        raise


#read
@router.get(
    "/languages",
    response_model=list[LanguageResponse]
)
def get_languages(
    db: Session = Depends(get_db)
):

    return db.scalars(
        select(Language)
        .order_by(Language.name)
    ).all()

#create - new language
@router.post(
    "/languages",
    response_model=LanguageResponse,
    status_code=201,
    dependencies=[
        Depends(require_csrf_header)
    ]
)
def create_language(
    data: LanguageCreate,
    db: Session = Depends(get_db)
):

    language = Language(
        name=data.name,
        code=data.code
    )

    db.add(language)

    save_language(db)

    db.refresh(language)

    return language


#update - edit language
@router.put(
    "/languages/{language_id}",
    response_model=LanguageResponse,
    dependencies=[
        Depends(require_csrf_header)
    ]
)
def update_language(
    language_id: int,
    data: LanguageUpdate,
    db: Session = Depends(get_db)
):

    language = get_language(
        language_id,
        db,
        lock=True
    )

    if language.code != data.code:

        collection_id = db.scalar(
            select(Collection.id)
            .where(
                Collection.language_id == language.id
            )
            .limit(1)
        )

        if collection_id is not None:

            raise HTTPException(
                status_code=409,
                detail="Нельзя изменить код используемого языка"
            )

    language.name = data.name

    language.code = data.code

    save_language(db)

    db.refresh(language)

    return language


#delete - remove language
@router.delete(
    "/languages/{language_id}",
    status_code=204,
    response_class=Response,
    dependencies=[
        Depends(require_csrf_header)
    ]
)
def delete_language(
    language_id: int,
    db: Session = Depends(get_db)
):

    language = get_language(
        language_id,
        db
    )

    db.delete(language)

    save_language(db)

    return Response(status_code=204)


#общая статитстика для админа 
@router.get(
    "/statistics",
    response_model=AdminStatisticsResponse
)
def get_admin_statistics(
    response: Response,
    db: Session = Depends(get_db)
):

    query = select(

        select(func.count(User.id))
        .scalar_subquery()
        .label("users"),

        select(func.count(User.id))
        .where(User.role == "admin")
        .scalar_subquery()
        .label("admins"),

        select(func.count(Language.id))
        .scalar_subquery()
        .label("languages"),

        select(func.count(Collection.id))
        .scalar_subquery()
        .label("collections"),

        select(func.count(Word.id))
        .scalar_subquery()
        .label("words"),

        select(func.count(ReviewHistory.id))
        .scalar_subquery()
        .label("reviews")
    )

    result = db.execute(query).mappings().one()

    response.headers["Cache-Control"] = "no-store"

    return AdminStatisticsResponse(**result)