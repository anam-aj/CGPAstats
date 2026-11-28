import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app
from etl.seed_mock_db import seed_database


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    mock_db = tmp_path_factory.mktemp("data") / "test_grades.db"
    seed_database(db_path=mock_db, students_per_prog=15)
    database.DB_PATH = mock_db
    with TestClient(app) as test_client:
        yield test_client


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_list_programmes(client):
    res = client.get("/api/cohort/programmes")
    assert res.status_code == 200
    assert "BCA_NEWOL" in res.json()["programmes"]


def test_cohort_summary_and_courses(client):
    res = client.get("/api/cohort/summary?programme=BCA_NEWOL")
    assert res.status_code == 200
    body = res.json()
    assert body["total_students"] == 15
    assert len(body["distribution"]) == 6

    courses_res = client.get("/api/cohort/courses?programme=BCA_NEWOL")
    assert courses_res.status_code == 200
    assert len(courses_res.json()["courses"]) > 0


def test_leaderboard_modes_are_anonymized(client):
    for mode in ("raw", "imputed"):
        res = client.get(f"/api/cohort/leaderboard?programme=BCA_NEWOL&mode={mode}&min_courses=5")
        assert res.status_code == 200
        entries = res.json()["entries"]
        assert len(entries) > 0
        first = entries[0]
        assert "masked_enrollment" in first
        assert "****" in first["masked_enrollment"]
        assert "Name" not in first
        assert "url" not in first


def test_student_lookup_valid_and_invalid(client):
    # Valid mock student ID seeded by seed_mock_db.py
    ok = client.get("/api/student/2452344165")
    assert ok.status_code == 200
    data = ok.json()
    assert data["enrollment_number"] == "2452344165"
    assert data["courses_taken"] > 0
    assert "cgpa" in data

    # Malformed enrollment ID
    bad = client.get("/api/student/123")
    assert bad.status_code == 400

    # Non-existent enrollment ID
    missing = client.get("/api/student/9999999999")
    assert missing.status_code == 404