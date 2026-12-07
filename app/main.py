from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(title = "LinguaFlow", description = "A web application for language learning and practice.", version = "1.0.0")

base_dir = Path(__file__).resolve().parent # Чтобы Python мог находить наши HTML, CSS и др независимо от того из какой директории мы запускаем 

app.mount(
    "/static",
    StaticFiles(directory=base_dir / "static"),
    name="static"
) 

templates = Jinja2Templates(directory=base_dir / "templates")

@app.get("/") #главная страница сайта 
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",  
        context = {"title": "LinguaFlow"}
    )

@app.get("/api/health") #проверка работоспособности сервера
def health_check():
    return {"status": "ok", "app": "LinguaFlow"}
    

