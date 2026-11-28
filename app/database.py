import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

# Default path: CGPAstats/data/grades.db (override with CGPASTATS_DB env var)
BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("CGPASTATS_DB", BASE_DIR / "data" / "grades.db"))


def get_connection() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database not found at {DB_PATH}. "
            "Copy your SQLite .db file to data/grades.db or run: python etl/seed_mock_db.py"
        )
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_indexes() -> None:
    """Create indexes on high-frequency lookup columns for fast API responses."""
    if not DB_PATH.exists():
        return
    with get_connection() as conn:
        conn.execute(
            'CREATE INDEX IF NOT EXISTS idx_marks_enrollment ON marks("Enrollment Number")'
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_marks_programme ON marks(Programme)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_marks_course ON marks(Course)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_marks_prog_course ON marks(Programme, Course)"
        )
        conn.commit()


def fetch_all(query: str, params: tuple = ()) -> list[dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]


def fetch_one(query: str, params: tuple = ()) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        cursor = conn.execute(query, params)
        row = cursor.fetchone()
        return dict(row) if row else None


def mask_enrollment(enrollment: Any) -> str:
    """Mask enrollment numbers for public anonymized views (e.g., 2452****65)."""
    text = str(enrollment)
    if len(text) >= 6:
        return f"{text[:4]}{'*' * (len(text) - 6)}{text[-2:]}"
    return "****"


# ---------------------------------------------------------------------------
# 1. SCHEMA & BASIC COUNT QUERIES (From your notebook)
# ---------------------------------------------------------------------------

def get_table_schema() -> list[dict[str, Any]]:
    return fetch_all("PRAGMA table_info(marks);")


def get_total_rows(programme: Optional[str] = None) -> int:
    if programme:
        row = fetch_one(
            "SELECT COUNT(*) AS total_rows FROM marks WHERE Programme = ?",
            (programme,),
        )
    else:
        row = fetch_one("SELECT COUNT(*) AS total_rows FROM marks")
    return int(row["total_rows"]) if row else 0


def get_total_students(programme: Optional[str] = None) -> int:
    if programme:
        row = fetch_one(
            'SELECT COUNT(DISTINCT "Enrollment Number") AS total_students '
            "FROM marks WHERE Programme = ?",
            (programme,),
        )
    else:
        row = fetch_one(
            'SELECT COUNT(*) AS total_students '
            'FROM (SELECT DISTINCT "Enrollment Number" FROM marks)'
        )
    return int(row["total_students"]) if row else 0


def get_programmes() -> list[str]:
    rows = fetch_all(
        "SELECT DISTINCT Programme FROM marks "
        "WHERE Programme IS NOT NULL AND TRIM(Programme) != '' "
        "ORDER BY Programme"
    )
    return [r["Programme"] for r in rows]


# ---------------------------------------------------------------------------
# 2. COHORT SUMMARY, DISTRIBUTION & STATS QUERIES
# ---------------------------------------------------------------------------

def get_summary_stats(programme: Optional[str] = None) -> dict[str, Any]:
    """Min, Max, Avg, Count for Term End Theory and Practical (your summary stats query)."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme,) if programme else ()
    query = f"""
        SELECT
            MIN("Term End Theory") AS min_theory,
            MAX("Term End Theory") AS max_theory,
            ROUND(AVG(CASE WHEN "Term End Theory" > 0 THEN "Term End Theory" END), 2) AS avg_theory,
            COUNT("Term End Theory") AS count_theory,
            MIN("Term End Practical") AS min_practical,
            MAX("Term End Practical") AS max_practical,
            ROUND(AVG(CASE WHEN "Term End Practical" > 0 THEN "Term End Practical" END), 2) AS avg_practical,
            COUNT("Term End Practical") AS count_practical
        FROM marks
        {where_clause}
    """
    row = fetch_one(query, params)
    return row or {}


def get_cohort_overview(programme: Optional[str] = None) -> dict[str, Any]:
    """KPI metrics for the dashboard header cards."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme,) if programme else ()
    query = f"""
        SELECT
            COUNT(DISTINCT "Enrollment Number") AS total_students,
            COUNT(*) AS total_records,
            ROUND(
                100.0 * SUM(CASE WHEN UPPER(TRIM(Status)) = 'COMPLETED' THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*), 0),
                1
            ) AS pass_rate,
            ROUND(
                AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE NULL
                    END
                ),
                1
            ) AS cohort_mean
        FROM marks
        {where_clause}
    """
    row = fetch_one(query, params)
    return {
        "total_students": int(row["total_students"] or 0),
        "total_records": int(row["total_records"] or 0),
        "pass_rate": float(row["pass_rate"] or 0.0),
        "cohort_mean": float(row["cohort_mean"] or 0.0),
    }


def get_score_distribution(programme: Optional[str] = None) -> list[dict[str, Any]]:
    """Groups students into average Term-End score brackets for the histogram."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme,) if programme else ()
    query = f"""
        WITH StudentAvg AS (
            SELECT
                "Enrollment Number",
                AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE NULL
                    END
                ) AS avg_score
            FROM marks
            {where_clause}
            GROUP BY "Enrollment Number"
            HAVING avg_score IS NOT NULL
        )
        SELECT
            SUM(CASE WHEN avg_score < 40 THEN 1 ELSE 0 END) AS b_lt40,
            SUM(CASE WHEN avg_score >= 40 AND avg_score < 50 THEN 1 ELSE 0 END) AS b_40_50,
            SUM(CASE WHEN avg_score >= 50 AND avg_score < 60 THEN 1 ELSE 0 END) AS b_50_60,
            SUM(CASE WHEN avg_score >= 60 AND avg_score < 70 THEN 1 ELSE 0 END) AS b_60_70,
            SUM(CASE WHEN avg_score >= 70 AND avg_score < 80 THEN 1 ELSE 0 END) AS b_70_80,
            SUM(CASE WHEN avg_score >= 80 THEN 1 ELSE 0 END) AS b_80_plus
        FROM StudentAvg
    """
    row = fetch_one(query, params) or {}
    return [
        {"label": "<40", "count": int(row.get("b_lt40") or 0)},
        {"label": "40-50", "count": int(row.get("b_40_50") or 0)},
        {"label": "50-60", "count": int(row.get("b_50_60") or 0)},
        {"label": "60-70", "count": int(row.get("b_60_70") or 0)},
        {"label": "70-80", "count": int(row.get("b_70_80") or 0)},
        {"label": "80+", "count": int(row.get("b_80_plus") or 0)},
    ]


def get_backs_summary(
    programme: Optional[str] = None, min_courses_taken: int = 1
) -> dict[str, Any]:
    """Cohort backs statistics (your StudentBacks CTE query)."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme, min_courses_taken) if programme else (min_courses_taken,)
    query = f"""
        WITH StudentBacks AS (
            SELECT
                "Enrollment Number",
                COUNT(Course) AS TotalCourses,
                SUM(
                    CASE
                        WHEN ("Term End Theory" > 0 AND "Term End Theory" < 40)
                          OR ("Term End Practical" > 0 AND "Term End Practical" < 40)
                        THEN 1 ELSE 0
                    END
                ) AS BacksCount
            FROM marks
            {where_clause}
            GROUP BY "Enrollment Number"
            HAVING COUNT(Course) >= ?
        )
        SELECT
            COUNT("Enrollment Number") AS eligible_students,
            ROUND(AVG(BacksCount), 2) AS avg_backs,
            COALESCE(MAX(BacksCount), 0) AS max_backs,
            COALESCE(MIN(BacksCount), 0) AS min_backs
        FROM StudentBacks
    """
    row = fetch_one(query, params) or {}
    return {
        "eligible_students": int(row.get("eligible_students") or 0),
        "avg_backs": float(row.get("avg_backs") or 0.0),
        "max_backs": int(row.get("max_backs") or 0),
        "min_backs": int(row.get("min_backs") or 0),
    }


# ---------------------------------------------------------------------------
# 3. COURSE-LEVEL QUERIES
# ---------------------------------------------------------------------------

def get_course_averages(programme: Optional[str] = None) -> list[dict[str, Any]]:
    """Average Term-End marks, assignment average, and completion rates per course."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme,) if programme else ()
    query = f"""
        SELECT
            Course AS code,
            ROUND(
                AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE NULL
                    END
                ),
                2
            ) AS avg_term_end,
            ROUND(
                AVG(CASE WHEN Assignment > 0 THEN Assignment ELSE NULL END),
                2
            ) AS avg_assignment,
            ROUND(
                100.0 * SUM(CASE WHEN UPPER(TRIM(Status)) = 'COMPLETED' THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*), 0),
                1
            ) AS pass_rate,
            COUNT(*) AS total_entries,
            SUM(CASE WHEN UPPER(TRIM(Status)) = 'COMPLETED' THEN 1 ELSE 0 END) AS passed_entries,
            SUM(
                CASE
                    WHEN ("Term End Theory" > 0 AND "Term End Theory" < 40)
                      OR ("Term End Practical" > 0 AND "Term End Practical" < 40)
                    THEN 1 ELSE 0
                END
            ) AS backs_entries
        FROM marks
        {where_clause}
        GROUP BY Course
        HAVING avg_term_end IS NOT NULL
        ORDER BY avg_term_end DESC
    """
    rows = fetch_all(query, params)
    return [
        {
            "code": r["code"],
            "avg": float(r["avg_term_end"] or 0.0),
            "avg_assignment": float(r["avg_assignment"] or 0.0),
            "pass_rate": float(r["pass_rate"] or 0.0),
            "total_entries": int(r["total_entries"] or 0),
            "passed_entries": int(r["passed_entries"] or 0),
            "backs_entries": int(r["backs_entries"] or 0),
        }
        for r in rows
    ]


def get_course_top_scores(
    course_code: str, programme: Optional[str] = None, limit: int = 24
) -> list[dict[str, Any]]:
    """Top scores for a specific course (your course_to_filter query, anonymized)."""
    if programme:
        query = """
            SELECT "Enrollment Number", Programme, Course, Assignment,
                   "Term End Theory", "Term End Practical", Status
            FROM marks
            WHERE Course = ? AND Programme = ?
            ORDER BY "Term End Theory" DESC, "Term End Practical" DESC
            LIMIT ?
        """
        rows = fetch_all(query, (course_code, programme, limit))
    else:
        query = """
            SELECT "Enrollment Number", Programme, Course, Assignment,
                   "Term End Theory", "Term End Practical", Status
            FROM marks
            WHERE Course = ?
            ORDER BY "Term End Theory" DESC, "Term End Practical" DESC
            LIMIT ?
        """
        rows = fetch_all(query, (course_code, limit))

    return [
        {
            "masked_enrollment": mask_enrollment(r["Enrollment Number"]),
            "programme": r["Programme"],
            "course": r["Course"],
            "assignment": float(r["Assignment"] or 0),
            "theory": float(r["Term End Theory"] or 0),
            "practical": float(r["Term End Practical"] or 0),
            "status": r["Status"],
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# 4. LEADERBOARD & PERFORMANCE CTE QUERIES (Your CGPA, Imputation & Backs CTEs)
# ---------------------------------------------------------------------------

def get_imputed_leaderboard(
    programme: Optional[str] = None, min_courses: int = 20, limit: int = 50
) -> list[dict[str, Any]]:
    """Your 9-CTE imputed 30/70 CGPA & Net Percentage query (anonymized for public API)."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme, min_courses, limit) if programme else (min_courses, limit)

    query = f"""
        WITH EligibleStudents AS (
            SELECT "Enrollment Number", MAX(Programme) AS Programme,
                   COUNT(Course) AS CoursesTakenByStudent
            FROM marks
            {where_clause}
            GROUP BY "Enrollment Number"
            HAVING COUNT(Course) >= ?
        ),
        StudentAssignmentAverages AS (
            SELECT m."Enrollment Number",
                   ROUND(AVG(CASE WHEN m.Assignment > 0 THEN m.Assignment ELSE NULL END), 2) AS avg_assignment
            FROM marks m
            JOIN EligibleStudents es ON m."Enrollment Number" = es."Enrollment Number"
            GROUP BY m."Enrollment Number"
        ),
        StudentTermEndAverages AS (
            SELECT m."Enrollment Number",
                   ROUND(AVG(
                       CASE
                           WHEN m."Term End Theory" > 0 AND m."Term End Practical" > 0
                               THEN (m."Term End Theory" + m."Term End Practical") / 2.0
                           WHEN m."Term End Theory" > 0 THEN m."Term End Theory"
                           WHEN m."Term End Practical" > 0 THEN m."Term End Practical"
                           ELSE NULL
                       END
                   ), 2) AS avg_term_end
            FROM marks m
            JOIN EligibleStudents es ON m."Enrollment Number" = es."Enrollment Number"
            GROUP BY m."Enrollment Number"
        ),
        ImputationAverages AS (
            SELECT m."Enrollment Number",
                   COALESCE(AVG(CASE WHEN m.Assignment > 0 THEN m.Assignment ELSE NULL END), 0) AS AvgAssignmentForImputation,
                   COALESCE(AVG(
                       CASE
                           WHEN m."Term End Theory" > 0 AND m."Term End Practical" > 0
                               THEN (m."Term End Theory" + m."Term End Practical") / 2.0
                           WHEN m."Term End Theory" > 0 THEN m."Term End Theory"
                           WHEN m."Term End Practical" > 0 THEN m."Term End Practical"
                           ELSE NULL
                       END
                   ), 0) AS AvgCombinedTermEndForImputation
            FROM marks m
            JOIN EligibleStudents es ON m."Enrollment Number" = es."Enrollment Number"
            GROUP BY m."Enrollment Number"
        ),
        ImputedMarks AS (
            SELECT m."Enrollment Number", m.Course, m.Status,
                   CASE WHEN m.Assignment = 0 THEN ia.AvgAssignmentForImputation ELSE m.Assignment END AS ImputedAssignment,
                   CASE
                       WHEN m."Term End Theory" = 0 AND m."Term End Practical" = 0 THEN ia.AvgCombinedTermEndForImputation
                       WHEN m."Term End Theory" = 0 THEN m."Term End Practical"
                       WHEN m."Term End Practical" = 0 THEN m."Term End Theory"
                       ELSE (m."Term End Theory" + m."Term End Practical") / 2.0
                   END AS ImputedTermEndScore
            FROM marks m
            JOIN EligibleStudents es ON m."Enrollment Number" = es."Enrollment Number"
            LEFT JOIN ImputationAverages ia ON m."Enrollment Number" = ia."Enrollment Number"
        ),
        WeightedScores AS (
            SELECT im."Enrollment Number", im.Course,
                   AVG((im.ImputedAssignment * 0.30) + (im.ImputedTermEndScore * 0.70)) AS Weighted_Total
            FROM ImputedMarks im
            GROUP BY im."Enrollment Number", im.Course
        ),
        GradePoints AS (
            SELECT ws."Enrollment Number", ws.Course, ws.Weighted_Total,
                   CASE
                       WHEN ws.Weighted_Total >= 85 THEN 10
                       WHEN ws.Weighted_Total >= 75 THEN 9
                       WHEN ws.Weighted_Total >= 65 THEN 8
                       WHEN ws.Weighted_Total >= 55 THEN 7
                       WHEN ws.Weighted_Total >= 50 THEN 6
                       WHEN ws.Weighted_Total >= 40 THEN 5
                       WHEN ws.Weighted_Total >= 35 THEN 4
                       ELSE 0
                   END AS GP
            FROM WeightedScores ws
        ),
        StudentCGPA AS (
            SELECT gp."Enrollment Number", ROUND(AVG(gp.GP), 2) AS cgpa
            FROM GradePoints gp
            GROUP BY gp."Enrollment Number"
        ),
        StudentNetPercentage AS (
            SELECT ws."Enrollment Number", ROUND(AVG(ws.Weighted_Total), 2) AS net_percentage
            FROM WeightedScores ws
            GROUP BY ws."Enrollment Number"
        )
        SELECT
            es."Enrollment Number" AS enrollment_number,
            es.Programme AS programme,
            es.CoursesTakenByStudent AS courses_taken,
            COALESCE(sta.avg_term_end, 0) AS avg_term_end,
            COALESCE(saa.avg_assignment, 0) AS avg_assignment,
            COALESCE(scgpa.cgpa, 0) AS cgpa,
            CASE
                WHEN snp.net_percentage >= 85 THEN 10
                WHEN snp.net_percentage >= 75 THEN 9
                WHEN snp.net_percentage >= 65 THEN 8
                WHEN snp.net_percentage >= 55 THEN 7
                WHEN snp.net_percentage >= 50 THEN 6
                WHEN snp.net_percentage >= 40 THEN 5
                WHEN snp.net_percentage >= 35 THEN 4
                ELSE 0
            END AS numerical_grade,
            CASE
                WHEN snp.net_percentage >= 85 THEN 'O (Outstanding)'
                WHEN snp.net_percentage >= 75 THEN 'A+ (Excellent)'
                WHEN snp.net_percentage >= 65 THEN 'A (Very Good)'
                WHEN snp.net_percentage >= 55 THEN 'B+ (Good)'
                WHEN snp.net_percentage >= 50 THEN 'B (Above Average)'
                WHEN snp.net_percentage >= 40 THEN 'C (Average)'
                WHEN snp.net_percentage >= 35 THEN 'D (Pass)'
                ELSE 'F (Fail)'
            END AS letter_grade,
            COALESCE(snp.net_percentage, 0) AS net_percentage
        FROM EligibleStudents es
        LEFT JOIN StudentAssignmentAverages saa ON es."Enrollment Number" = saa."Enrollment Number"
        LEFT JOIN StudentTermEndAverages sta ON es."Enrollment Number" = sta."Enrollment Number"
        LEFT JOIN StudentCGPA scgpa ON es."Enrollment Number" = scgpa."Enrollment Number"
        LEFT JOIN StudentNetPercentage snp ON es."Enrollment Number" = snp."Enrollment Number"
        ORDER BY net_percentage DESC
        LIMIT ?
    """
    rows = fetch_all(query, params)
    for r in rows:
        r["masked_enrollment"] = mask_enrollment(r.pop("enrollment_number"))
    return rows


def get_raw_leaderboard(
    programme: Optional[str] = None, min_courses: int = 20, limit: int = 25
) -> list[dict[str, Any]]:
    """Your non-imputed 30/70 CourseWeightedScores CTE query (anonymized for public API)."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme, min_courses, limit) if programme else (min_courses, limit)

    query = f"""
        WITH CourseWeightedScores AS (
            SELECT
                "Enrollment Number",
                Programme,
                Course,
                Assignment,
                "Term End Theory",
                "Term End Practical",
                (Assignment * 0.30) + (
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE 0
                    END * 0.70
                ) AS Course_Percentage
            FROM marks
            {where_clause}
        ),
        CourseGradePoints AS (
            SELECT
                "Enrollment Number",
                Programme,
                Course,
                Assignment,
                "Term End Theory",
                "Term End Practical",
                Course_Percentage,
                CASE
                    WHEN Course_Percentage >= 85 THEN 10.0
                    WHEN Course_Percentage >= 75 THEN 9.0
                    WHEN Course_Percentage >= 65 THEN 8.0
                    WHEN Course_Percentage >= 55 THEN 7.0
                    WHEN Course_Percentage >= 50 THEN 6.0
                    WHEN Course_Percentage >= 40 THEN 5.0
                    WHEN Course_Percentage >= 35 THEN 4.0
                    ELSE 0.0
                END AS Course_GP
            FROM CourseWeightedScores
        ),
        StudentAggregates AS (
            SELECT
                "Enrollment Number",
                MAX(Programme) AS programme,
                COUNT(Course) AS courses_taken,
                ROUND(AVG(Course_GP), 2) AS cgpa,
                ROUND(AVG(Course_Percentage), 2) AS net_percentage,
                ROUND(AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE 0
                    END
                ), 2) AS avg_term_end,
                ROUND(AVG(Assignment), 2) AS avg_assignment
            FROM CourseGradePoints
            GROUP BY "Enrollment Number"
        )
        SELECT
            "Enrollment Number" AS enrollment_number,
            programme,
            courses_taken,
            avg_term_end,
            avg_assignment,
            cgpa,
            CASE
                WHEN net_percentage >= 85 THEN 10
                WHEN net_percentage >= 75 THEN 9
                WHEN net_percentage >= 65 THEN 8
                WHEN net_percentage >= 55 THEN 7
                WHEN net_percentage >= 50 THEN 6
                WHEN net_percentage >= 40 THEN 5
                WHEN net_percentage >= 35 THEN 4
                ELSE 0
            END AS numerical_grade,
            CASE
                WHEN net_percentage >= 85 THEN 'O (Outstanding)'
                WHEN net_percentage >= 75 THEN 'A+ (Excellent)'
                WHEN net_percentage >= 65 THEN 'A (Very Good)'
                WHEN net_percentage >= 55 THEN 'B+ (Good)'
                WHEN net_percentage >= 50 THEN 'B (Above Average)'
                WHEN net_percentage >= 40 THEN 'C (Average)'
                WHEN net_percentage >= 35 THEN 'D (Pass)'
                ELSE 'F (Fail)'
            END AS letter_grade,
            net_percentage
        FROM StudentAggregates
        WHERE courses_taken >= ?
        ORDER BY net_percentage DESC
        LIMIT ?
    """
    rows = fetch_all(query, params)
    for r in rows:
        r["masked_enrollment"] = mask_enrollment(r.pop("enrollment_number"))
    return rows


def get_student_performance_summary(
    programme: Optional[str] = None, min_courses: int = 20, limit: int = 100
) -> list[dict[str, Any]]:
    """Your Zero-Score, Backs, and Courses-Passed summary query (anonymized)."""
    where_clause = "WHERE Programme = ?" if programme else ""
    params = (programme, min_courses, limit) if programme else (min_courses, limit)

    query = f"""
        SELECT
            "Enrollment Number" AS enrollment_number,
            MAX(Programme) AS programme,
            COUNT(Course) AS courses_taken,
            SUM(CASE WHEN "Term End Theory" = 0 AND "Term End Practical" = 0 THEN 1 ELSE 0 END) AS zero_score_courses,
            SUM(
                CASE
                    WHEN ("Term End Theory" > 0 AND "Term End Theory" < 40)
                      OR ("Term End Practical" > 0 AND "Term End Practical" < 40)
                    THEN 1 ELSE 0
                END
            ) AS backs_count,
            SUM(
                CASE
                    WHEN (
                        CASE
                            WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                                THEN ("Term End Theory" + "Term End Practical") / 2.0
                            WHEN "Term End Theory" > 0 THEN "Term End Theory"
                            WHEN "Term End Practical" > 0 THEN "Term End Practical"
                            ELSE 0
                        END
                    ) >= 40 THEN 1 ELSE 0
                END
            ) AS courses_passed
        FROM marks
        {where_clause}
        GROUP BY "Enrollment Number"
        HAVING COUNT(Course) >= ?
        ORDER BY backs_count ASC, courses_passed DESC
        LIMIT ?
    """
    rows = fetch_all(query, params)
    for r in rows:
        r["masked_enrollment"] = mask_enrollment(r.pop("enrollment_number"))
    return rows


def get_programme_trends() -> list[dict[str, Any]]:
    """Cross-programme comparison for the /trends page."""
    query = """
        SELECT
            Programme AS programme,
            COUNT(DISTINCT "Enrollment Number") AS students,
            COUNT(*) AS records,
            ROUND(
                100.0 * SUM(CASE WHEN UPPER(TRIM(Status)) = 'COMPLETED' THEN 1 ELSE 0 END)
                / NULLIF(COUNT(*), 0),
                1
            ) AS pass_rate,
            ROUND(
                AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE NULL
                    END
                ),
                1
            ) AS mean_term_end,
            ROUND(AVG(CASE WHEN Assignment > 0 THEN Assignment ELSE NULL END), 1) AS mean_assignment
        FROM marks
        WHERE Programme IS NOT NULL AND TRIM(Programme) != ''
        GROUP BY Programme
        ORDER BY students DESC
    """
    return fetch_all(query)


# ---------------------------------------------------------------------------
# 5. INDIVIDUAL STUDENT LOOKUP QUERIES
# ---------------------------------------------------------------------------

def get_student_records(enrollment_no: str) -> list[dict[str, Any]]:
    """Fetch all course rows for a specific enrollment number (your raw inspect query)."""
    # Supports databases where Enrollment Number is stored as INTEGER or TEXT
    enroll_val: Any = int(enrollment_no) if enrollment_no.isdigit() else enrollment_no
    query = """
        SELECT
            "Enrollment Number" AS enrollment_number,
            Programme AS programme,
            Course AS course,
            Assignment AS assignment,
            "Term End Theory" AS theory,
            "Term End Practical" AS practical,
            Status AS status
        FROM marks
        WHERE "Enrollment Number" = ?
        ORDER BY Course ASC
    """
    return fetch_all(query, (enroll_val,))


def get_student_percentile(programme: str, student_avg: float) -> float:
    """Calculate what percentage of cohort peers scored at or below this student's average."""
    query = """
        WITH StudentAverages AS (
            SELECT
                "Enrollment Number",
                AVG(
                    CASE
                        WHEN "Term End Theory" > 0 AND "Term End Practical" > 0
                            THEN ("Term End Theory" + "Term End Practical") / 2.0
                        WHEN "Term End Theory" > 0 THEN "Term End Theory"
                        WHEN "Term End Practical" > 0 THEN "Term End Practical"
                        ELSE NULL
                    END
                ) AS avg_score
            FROM marks
            WHERE Programme = ?
            GROUP BY "Enrollment Number"
            HAVING avg_score IS NOT NULL
        )
        SELECT
            COUNT(*) AS total_peers,
            SUM(CASE WHEN avg_score <= ? THEN 1 ELSE 0 END) AS peers_below_or_equal
        FROM StudentAverages
    """
    row = fetch_one(query, (programme, student_avg))
    if not row or not row["total_peers"]:
        return 50.0
    return round((row["peers_below_or_equal"] / row["total_peers"]) * 100.0, 1)


def search_students_by_name_local_only(name_substring: str) -> list[dict[str, Any]]:
    """
    Preserved from your notebook for local/admin CLI analysis only.
    Intentionally NOT mounted as a public API endpoint to protect student privacy.
    """
    query = """
        SELECT "Enrollment Number", Name, COUNT(Status) AS "Courses Taken"
        FROM marks
        WHERE Name LIKE ?
        GROUP BY "Enrollment Number", Name
    """
    return fetch_all(query, (f"%{name_substring}%",))