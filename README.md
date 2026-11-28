# Cohort Grade & Performance Analytics (cgpastats.in)
# ETL Pipeline & Cohort Analytics Portal

A multi-tiered web application that transforms unstructured university public grade cards into an indexed SQLite analytics engine, served through a FastAPI REST API and an interactive frontend.

## Architecture
- **ETL (`etl/`)**: Extracts student rosters from multi-page PDFs (`pdfplumber`), resolves grade-card URLs, scrapes course marks into SQLite with retry handling, and builds indexes.
- **API (`app/`)**: Modular FastAPI backend with Pydantic response schemas, parameterized SQLite queries, 30/70 weighted IGNOU CGPA calculations, and interactive Swagger docs at `/docs`.
- **Frontend (`frontend/`)**: Multi-page portal (Overview, Subjects, Trends, Methodology, About) built with Tailwind CSS and Chart.js.

## Privacy by Design
- Real student databases, CSVs, and PDFs are excluded via `.gitignore`.
- Public endpoints mask enrollment numbers and omit student names and grade-card URLs.

## Quickstart (Using Mock Data)
```bash
pip install -r requirements.txt
python etl/seed_mock_db.py
uvicorn app.main:app --reload
```
Open `[http://127.0.0.1:8000](http://127.0.0.1:8000)` (or `[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)` for Swagger UI).

## Running with Your Real SQLite Database
Copy your `.db` file to `data/grades.db` (or set `CGPASTATS_DB=/path/to/your.db`) and start Uvicorn.

## Running Tests
```bash
pytest
```