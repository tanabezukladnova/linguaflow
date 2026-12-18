
from pathlib import Path

from fastapi import FastAPI, Request, Depends, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import Language
from app.schemas import LanguageResponse

from fastapi.responses import RedirectResponse

from app.routers import admin, auth, collections, reviews, statistics, words
from app.models import User
from app.security import get_optional_user


app = FastAPI(
    title="LinguaFlow",
    description="Приложение для изучения иностранных языков",
    version="0.1.0"
)
app.include_router(auth.router)
app.include_router(collections.router)
app.include_router(words.router)
app.include_router(reviews.router)
app.include_router(statistics.router)
app.include_router(admin.router)


base_dir = Path(__file__).resolve().parent

app.mount(
    "/static",
    StaticFiles(directory=base_dir / "static"),
    name="static"
)

templates = Jinja2Templates(
    directory=base_dir / "templates"
)


@app.get("/collections")
def collections_page(
    request: Request,
    user: User | None = Depends(get_optional_user)
):
    if user is None:
        return RedirectResponse(url="/login", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="collections.html",
        context={"title": "Мои коллекции", "user": user},
        headers={"Cache-Control": "no-store"}
    )


# главная страница
@app.get("/collections/{collection_id}")
def dictionary_page(
    collection_id: int, request: Request,
    user: User | None = Depends(get_optional_user), db: Session = Depends(get_db)
):
    if user is None:
        return RedirectResponse(url="/login", status_code=303)
    collection = collections.get_owned_collection(db, collection_id, user.id)
    return templates.TemplateResponse(
        request=request, name="words.html",
        context={"title": collection.name, "collection": collection, "user": user},
        headers={"Cache-Control": "no-store"}
    )


@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"title": "LinguaFlow"}
    )


# проверка работы сервера
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "app": "LinguaFlow"
    }


# проверка подключения к базе данных
@app.get("/api/db-health")
def db_health(db: Session = Depends(get_db)):
    try:
        db.execute(text("select 1"))

        return {
            "status": "ok",
            "database": "connected"
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )


# получение списка иностранных языков
@app.get("/api/languages", response_model=list[LanguageResponse])
def get_languages(db: Session = Depends(get_db)):
    try:
        languages = db.scalars(
            select(Language).order_by(Language.id)
        ).all()

        return languages

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database unavailable"
        )

    
@app.get("/register")
def register_page(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={
            "title": "Регистрация"
        }
    )


@app.get("/login")
def login_page(request: Request):

    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "title": "Вход"
        }
    )


@app.get("/dashboard")
def dashboard_page(
    request: Request,
    user: User | None = Depends(get_optional_user)
):

    if user is None:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "title": "Личный кабинет",
            "user": user
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


@app.get("/review")
def review_page(
    request: Request,
    collection_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user)
):

    if user is None:

        return RedirectResponse(
            url="/login",
            status_code=303
        )

    collection = None

    if collection_id is not None:

        collection = collections.get_owned_collection(
            db,
            collection_id,
            user.id
        )

    return templates.TemplateResponse(
        request=request,
        name="review.html",
        context={
            "title": "Повторение слов",
            "user": user,
            "collection": collection
        },
        headers={
            "Cache-Control": "no-store"
        }
    )



# Статистика обучения
@app.get("/statistics")
def statistics_page(
    request: Request,
    user: User | None = Depends(get_optional_user)
):

    if user is None:
        return RedirectResponse(
            url="/login",
            status_code=303
        )

    return templates.TemplateResponse(
        request=request,
        name="statistics.html",
        context={
            "title": "Статистика обучения",
            "user": user
        },
        headers={
            "Cache-Control": "no-store"
        }
    )


#маршрут административной страницы
@app.get("/admin")
def admin_page(
    request: Request,
    user: User | None = Depends(get_optional_user)
):

    if user is None:

        return RedirectResponse(
            url="/login",
            status_code=303
        )

    if user.role != "admin":

        raise HTTPException(
            status_code=403,
            detail="Administrator access required"
        )

    return templates.TemplateResponse(
        request=request,
        name="admin.html",
        context={
            "title": "Панель администратора",
            "user": user
        },
        headers={
            "Cache-Control": "no-store"
        }
    )
