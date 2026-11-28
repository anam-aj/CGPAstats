import re

from fastapi import APIRouter, HTTPException

from app import database
from app.schemas import StudentAuditResponse, StudentCourseRow

router = APIRouter(prefix="/api/student", tags=["Student Lookup"])

ENROLLMENT_REGEX = re.compile(r"^\d{9,10}$")


def _grade_from_percentage(pct: float) -> tuple[int, str]:
    """IGNOU 10-point grading scale matching your SQL CASE logic."""
    if pct >= 85:
        return 10, "O (Outstanding)"
    if pct >= 75:
        return 9, "A+ (Excellent)"
    if pct >= 65:
        return 8, "A (Very Good)"
    if pct >= 55:
        return 7, "B+ (Good)"
    if pct >= 50:
        return 6, "B (Above Average)"
    if pct >= 40:
        return 5, "C (Average)"
    if pct >= 35:
        return 4, "D (Pass)"
    return 0, "F (Fail)"


@router.get("/{enrollment_no}", response_model=StudentAuditResponse)
def get_student_audit(enrollment_no: str):
    enrollment_clean = enrollment_no.strip()
    if not ENROLLMENT_REGEX.match(enrollment_clean):
        raise HTTPException(
            status_code=400,
            detail="Enrollment number must be 9 or 10 digits.",
        )

    records = database.get_student_records(enrollment_clean)
    if not records:
        raise HTTPException(
            status_code=404,
            detail=f"No grade card records found for enrollment number {enrollment_clean}.",
        )

    programme = records[0]["programme"] or "UNKNOWN"
    cohort_courses = database.get_course_averages(programme)
    cohort_avg_map = {c["code"]: c["avg"] for c in cohort_courses}

    course_rows: list[StudentCourseRow] = []
    term_end_scores: list[float] = []
    assignment_scores: list[float] = []
    weighted_scores: list[float] = []
    grade_points: list[float] = []

    completed_count = 0
    zero_score_count = 0
    backs_count = 0

    for row in records:
        assignment = float(row["assignment"] or 0.0)
        theory = float(row["theory"] or 0.0)
        practical = float(row["practical"] or 0.0)
        status = str(row["status"] or "NOT COMPLETED").strip()

        # Combined Term-End score matching your SQL logic
        if theory > 0 and practical > 0:
            term_end = (theory + practical) / 2.0
        elif theory > 0:
            term_end = theory
        elif practical > 0:
            term_end = practical
        else:
            term_end = 0.0

        if theory == 0 and practical == 0:
            zero_score_count += 1
        if (0 < theory < 40) or (0 < practical < 40):
            backs_count += 1
        if status.upper() == "COMPLETED":
            completed_count += 1

        if term_end > 0:
            term_end_scores.append(term_end)
        if assignment > 0:
            assignment_scores.append(assignment)

        weighted = round((assignment * 0.30) + (term_end * 0.70), 2)
        gp, _ = _grade_from_percentage(weighted)
        weighted_scores.append(weighted)
        grade_points.append(float(gp))

        c_avg = cohort_avg_map.get(row["course"], 0.0)
        diff = round(term_end - c_avg, 1) if term_end > 0 else round(-c_avg, 1)

        course_rows.append(
            StudentCourseRow(
                code=row["course"],
                assignment=assignment,
                theory=theory,
                practical=practical,
                term_end_score=round(term_end, 1),
                weighted_percentage=weighted,
                grade_point=float(gp),
                cohort_avg=round(c_avg, 1),
                diff=diff,
                status=status,
            )
        )

    avg_term_end = round(sum(term_end_scores) / len(term_end_scores), 1) if term_end_scores else 0.0
    avg_assignment = round(sum(assignment_scores) / len(assignment_scores), 1) if assignment_scores else 0.0
    net_percentage = round(sum(weighted_scores) / len(weighted_scores), 2) if weighted_scores else 0.0
    cgpa = round(sum(grade_points) / len(grade_points), 2) if grade_points else 0.0
    num_grade, letter_grade = _grade_from_percentage(net_percentage)

    percentile = database.get_student_percentile(programme, avg_term_end)
    top_pct = max(1, round(100 - percentile))

    return StudentAuditResponse(
        enrollment_number=enrollment_clean,
        programme=programme,
        courses_taken=len(records),
        average_term_end=avg_term_end,
        average_assignment=avg_assignment,
        net_percentage=net_percentage,
        cgpa=cgpa,
        numerical_grade=num_grade,
        letter_grade=letter_grade,
        percentile=percentile,
        top_percent_label=f"Top {top_pct}%",
        completed_count=completed_count,
        pending_count=len(records) - completed_count,
        zero_score_count=zero_score_count,
        backs_count=backs_count,
        courses=course_rows,
    )