from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query

from app import database
from app.schemas import CohortCoursesResponse, CohortSummaryResponse

router = APIRouter(prefix="/api/cohort", tags=["Cohort Analytics"])


@router.get("/programmes")
def list_programmes():
    programmes = database.get_programmes()
    return {"programmes": programmes}


@router.get("/summary", response_model=CohortSummaryResponse)
def cohort_summary(programme: Optional[str] = Query(default=None)):
    overview = database.get_cohort_overview(programme)
    if overview["total_records"] == 0:
        raise HTTPException(
            status_code=404,
            detail=f"No records found for programme '{programme or 'ALL'}'.",
        )
    return CohortSummaryResponse(
        programme=programme or "ALL",
        total_students=overview["total_students"],
        total_records=overview["total_records"],
        pass_rate=overview["pass_rate"],
        cohort_mean=overview["cohort_mean"],
        distribution=database.get_score_distribution(programme),
        summary_stats=database.get_summary_stats(programme),
        backs_summary=database.get_backs_summary(programme, min_courses_taken=1),
    )


@router.get("/courses", response_model=CohortCoursesResponse)
def cohort_courses(programme: Optional[str] = Query(default=None)):
    courses = database.get_course_averages(programme)
    return CohortCoursesResponse(programme=programme or "ALL", courses=courses)


@router.get("/course/{course_code}")
def course_top_scores(
    course_code: str,
    programme: Optional[str] = Query(default=None),
    limit: int = Query(default=24, ge=1, le=100),
):
    rows = database.get_course_top_scores(course_code.upper(), programme, limit)
    if not rows:
        raise HTTPException(status_code=404, detail=f"Course '{course_code}' not found.")
    return {"course": course_code.upper(), "programme": programme or "ALL", "top_scores": rows}


@router.get("/leaderboard")
def anonymized_leaderboard(
    programme: Optional[str] = Query(default=None),
    mode: Literal["raw", "imputed"] = Query(default="raw"),
    min_courses: int = Query(default=10, ge=1, le=50),
    limit: int = Query(default=25, ge=1, le=100),
):
    if mode == "imputed":
        rows = database.get_imputed_leaderboard(programme, min_courses, limit)
    else:
        rows = database.get_raw_leaderboard(programme, min_courses, limit)
    return {
        "programme": programme or "ALL",
        "mode": mode,
        "min_courses": min_courses,
        "entries": rows,
    }


@router.get("/performance")
def anonymized_performance(
    programme: Optional[str] = Query(default=None),
    min_courses: int = Query(default=10, ge=1, le=50),
    limit: int = Query(default=50, ge=1, le=200),
):
    rows = database.get_student_performance_summary(programme, min_courses, limit)
    return {"programme": programme or "ALL", "min_courses": min_courses, "entries": rows}


@router.get("/trends")
def programme_trends():
    return {"programmes": database.get_programme_trends()}