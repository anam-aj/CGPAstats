import os
import random
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "grades.db"

PROGRAMME_COURSES = {
    "BCA_NEWOL": [
        ("BCS-011", False, 65),
        ("BCS-012", False, 52),
        ("BCSL-013", True, 78),
        ("FEG-02", False, 68),
        ("ECO-01", False, 60),
        ("MCS-011", False, 56),
        ("MCS-012", False, 58),
        ("BCSL-021", True, 76),
    ],
    "BCA": [
        ("BCS-011", False, 62),
        ("BCS-012", False, 49),
        ("MCS-011", False, 55),
        ("MCS-012", False, 57),
        ("BCSL-021", True, 75),
        ("BCS-031", False, 60),
    ],
    "BCAOL": [
        ("BCS-011", False, 64),
        ("BCS-012", False, 54),
        ("BCSL-013", True, 79),
        ("FEG-02", False, 67),
        ("MCS-011", False, 58),
    ],
    "BCA_NEW": [
        ("BCS-111", False, 66),
        ("BCS-131", False, 53),
        ("BCSL-135", True, 80),
        ("BEVAE-181", False, 72),
        ("MCS-201", False, 61),
    ],
}


def seed_database(db_path: Path = DEFAULT_DB_PATH, students_per_prog: int = 80) -> Path:
    rng = random.Random(42)
    rows = []
    base_enroll = 2452344165  # First mock ID matches the UI demo button

    idx = 0
    for programme, courses in PROGRAMME_COURSES.items():
        for _ in range(students_per_prog):
            enroll = base_enroll + idx
            idx += 1
            student_skill = rng.gauss(0, 11)

            for code, is_lab, base_mean in courses:
                assignment = max(0, min(100, round(rng.gauss(76 + student_skill * 0.4, 9))))
                raw_score = max(0, min(100, round(rng.gauss(base_mean + student_skill, 13))))

                # Simulate ~6% unattempted zero-score entries
                if rng.random() < 0.06:
                    theory, practical = 0, 0
                    status = "NOT COMPLETED"
                else:
                    theory = 0 if is_lab else raw_score
                    practical = raw_score if is_lab else 0
                    status = "COMPLETED" if raw_score >= 40 and assignment >= 40 else "NOT COMPLETED"

                rows.append(
                    {
                        "Enrollment Number": enroll,
                        "Name": f"STUDENT_{enroll}",
                        "Programme": programme,
                        "Course": code,
                        "Assignment": float(assignment),
                        "Term End Theory": float(theory),
                        "Term End Practical": float(practical),
                        "Status": status,
                        "url": f"https://example.invalid/gradecard?eno={enroll}&prog={programme}",
                    }
                )

    df = pd.DataFrame(rows)
    os.makedirs(db_path.parent, exist_ok=True)

    with sqlite3.connect(db_path) as conn:
        df.to_sql("marks", conn, if_exists="replace", index=False)
        conn.execute('CREATE INDEX IF NOT EXISTS idx_marks_enrollment ON marks("Enrollment Number")')
        conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_programme ON marks(Programme)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_course ON marks(Course)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_prog_course ON marks(Programme, Course)")
        conn.commit()

    print(f"Seeded mock database at {db_path} with {len(df)} rows across {idx} students.")
    return db_path


if __name__ == "__main__":
    seed_database()