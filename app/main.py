
from pathlib import Path

from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import Language
from app.schemas import LanguageResponse


app = FastAPI(
    title="LinguaFlow",
    description="Приложение для изучения иностранных языков",
    version="0.1.0"
)

base_dir = Path(__file__).resolve().parent

app.mount(
    "/static",
    StaticFiles(directory=base_dir / "static"),
    name="static"
)

templates = Jinja2Templates(
    directory=base_dir / "templates"
)


# главная страница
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

    

