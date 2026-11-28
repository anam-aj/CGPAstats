from pydantic import BaseModel


class DistributionBucket(BaseModel):
    label: str
    count: int


class SummaryStats(BaseModel):
    min_theory: float | None = 0
    max_theory: float | None = 0
    avg_theory: float | None = 0
    count_theory: int = 0
    min_practical: float | None = 0
    max_practical: float | None = 0
    avg_practical: float | None = 0
    count_practical: int = 0


class BacksSummary(BaseModel):
    eligible_students: int
    avg_backs: float
    max_backs: int
    min_backs: int


class CohortSummaryResponse(BaseModel):
    programme: str
    total_students: int
    total_records: int
    pass_rate: float
    cohort_mean: float
    distribution: list[DistributionBucket]
    summary_stats: SummaryStats
    backs_summary: BacksSummary


class CourseStat(BaseModel):
    code: str
    avg: float
    avg_assignment: float
    pass_rate: float
    total_entries: int
    passed_entries: int
    backs_entries: int


class CohortCoursesResponse(BaseModel):
    programme: str
    courses: list[CourseStat]


class StudentCourseRow(BaseModel):
    code: str
    assignment: float
    theory: float
    practical: float
    term_end_score: float
    weighted_percentage: float
    grade_point: float
    cohort_avg: float
    diff: float
    status: str


class StudentAuditResponse(BaseModel):
    enrollment_number: str
    programme: str
    courses_taken: int
    average_term_end: float
    average_assignment: float
    net_percentage: float
    cgpa: float
    numerical_grade: int
    letter_grade: str
    percentile: float
    top_percent_label: str
    completed_count: int
    pending_count: int
    zero_score_count: int
    backs_count: int
    courses: list[StudentCourseRow]