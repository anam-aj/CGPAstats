from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.database import ensure_indexes
from app.routers import cohort, student

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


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


@app.get("/api/health", tags=["System"])
def health_check():
    return {"status": "ok"}


# HTML Page Routes
@app.get("/", include_in_schema=False)
def serve_index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/subjects", include_in_schema=False)
def serve_subjects():
    return FileResponse(FRONTEND_DIR / "subjects.html")


@app.get("/trends", include_in_schema=False)
def serve_trends():
    return FileResponse(FRONTEND_DIR / "trends.html")


@app.get("/methodology", include_in_schema=False)
def serve_methodology():
    return FileResponse(FRONTEND_DIR / "methodology.html")


@app.get("/about", include_in_schema=False)
def serve_about():
    return FileResponse(FRONTEND_DIR / "about.html")