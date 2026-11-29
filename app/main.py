from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
# from fastapi.responses import FileResponse

from app.database import ensure_indexes
from app.routers import cohort, student

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
templates = Jinja2Templates(directory=FRONTEND_DIR)


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_indexes()
    yield


app = FastAPI(
    title="Cohort Grade & Performance Analytics (CGPA) API",
    description="Anonymized IGNOU academic cohort analytics and personal grade audit portal.",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount API routers
app.include_router(cohort.router)
app.include_router(student.router)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR / "static"), name="static")


@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok"}


# HTML Page Routes
@app.get("/", include_in_schema=False)
def serve_index(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"active_page": "overview"},
    )


@app.get("/subjects", include_in_schema=False)
def serve_subjects(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="subjects.html",
        context={"active_page": "subjects"})


@app.get("/trends", include_in_schema=False)
def serve_trends(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="trends.html",
        context={"active_page": "trends"})


@app.get("/methodology", include_in_schema=False)
def serve_methodology(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="methodology.html",
        context={"active_page": "methodology"})


@app.get("/about", include_in_schema=False)
def serve_about(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={"active_page": "about"})
