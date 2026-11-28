import os
import sqlite3
import time
from datetime import datetime
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INPUT_CSV = DATA_DIR / "student_data_final.csv"
LIVE_DB_PATH = DATA_DIR / "grades.db"


def read_csv_into_dataframe(file_path: Path) -> pd.DataFrame:
    columns = ["Enrollment Number", "Name", "Grade Card Link", "Programme Name"]
    data_frame = pd.read_csv(file_path, header=None, names=columns)
    print(f"Read {data_frame.shape[0]} rows and {data_frame.shape[1]} columns from {file_path}")
    return data_frame


def format_data_frame(master_df: pd.DataFrame) -> pd.DataFrame:
    new_order = [
        "Enrollment No",
        "Student Name",
        "Programme",
        "COURSE",
        "Asgn1",
        "TERM END THEORY",
        "LAB1",
        "STATUS",
        "url",
    ]
    master_df = master_df[new_order]
    master_df = master_df.rename(
        columns={
            "Enrollment No": "Enrollment Number",
            "Student Name": "Name",
            "COURSE": "Course",
            "Asgn1": "Assignment",
            "TERM END THEORY": "Term End Theory",
            "LAB1": "Term End Practical",
            "STATUS": "Status",
        }
    )
    return master_df


def clean_data(student_df: pd.DataFrame) -> pd.DataFrame:
    student_df = student_df.dropna(subset=[student_df.columns[0]])
    student_df = student_df.replace("-", "0")
    keep_columns = ["COURSE", "Asgn1", "TERM END THEORY", "LAB1", "STATUS"]
    student_df = student_df[keep_columns].copy()

    cols_to_fix = ["Asgn1", "TERM END THEORY", "LAB1"]
    student_df[cols_to_fix] = student_df[cols_to_fix].apply(pd.to_numeric, errors="coerce")
    student_df[cols_to_fix] = student_df[cols_to_fix].fillna(0)
    return student_df


def _create_indexes(conn: sqlite3.Connection) -> None:
    conn.execute('CREATE INDEX IF NOT EXISTS idx_marks_enrollment ON marks("Enrollment Number")')
    conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_programme ON marks(Programme)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_course ON marks(Course)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_marks_prog_course ON marks(Programme, Course)")
    conn.commit()


def save_data(all_student_data: list[pd.DataFrame]) -> None:
    if not all_student_data:
        print("No data collected.")
        return

    os.makedirs(DATA_DIR, exist_ok=True)
    master_df = pd.concat(all_student_data, ignore_index=True)
    master_df = format_data_frame(master_df)

    # Timestamped snapshot (cross-platform filename using hyphens instead of colons)
    now = datetime.now()
    date_str = now.strftime("%d-%B-%Y")
    time_str = now.strftime("%I-%M%p")
    row_count = f"{master_df.shape[0]:05}"

    csv_path = DATA_DIR / f"CSV_BCA_NEWOL_{date_str}_{time_str}_rows-{row_count}.csv"
    snapshot_db = DATA_DIR / f"DB_BCA_NEWOL_{date_str}_{time_str}_rows-{row_count}.db"

    master_df.to_csv(csv_path, index=False)
    print(f"Saved CSV snapshot: {csv_path} ({master_df.shape[0]} rows)")

    # Write both timestamped backup and live data/grades.db
    for db_path in (snapshot_db, LIVE_DB_PATH):
        with sqlite3.connect(db_path) as conn:
            master_df.to_sql("marks", conn, if_exists="replace", index=False)
            _create_indexes(conn)
            count = pd.read_sql("SELECT COUNT(*) FROM marks", conn).iloc[0, 0]
            print(f"Saved SQLite DB: {db_path} ({count} rows)")


def scrape_data(data_frame: pd.DataFrame) -> list[pd.DataFrame]:
    df = data_frame.dropna(subset=["Grade Card Link"]).reset_index(drop=True)
    urls = df["Grade Card Link"].tolist()
    all_student_data = []

    total_table = 0
    table_found = 0
    table_not_found = 0
    table_skipped = 0

    print("\nStarting Scraper...\n")

    scraper_session = requests.Session()
    scraper_session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
        }
    )

    for index, url in enumerate(urls):
        if not isinstance(url, str) or not url.startswith("http"):
            continue
        total_table += 1
        attempts = 0
        max_attempts = 3

        while attempts < max_attempts:
            try:
                response = scraper_session.get(url, timeout=15)
                response.raise_for_status()
                tables = pd.read_html(
                    StringIO(response.text),
                    attrs={"id": "ctl00_ContentPlaceHolder1_gvDetail"},
                )

                if tables:
                    student_df = clean_data(tables[0])
                    name = df.iloc[index]["Name"]
                    enrollment = df.iloc[index]["Enrollment Number"]
                    programme = df.iloc[index]["Programme Name"]

                    student_df["Student Name"] = name
                    student_df["Enrollment No"] = enrollment
                    student_df["Programme"] = programme
                    student_df["url"] = url

                    all_student_data.append(student_df)
                    print(f"[{index + 1}/{len(urls)}] Scraped: {enrollment} ({programme})")
                    table_found += 1
                    break

            except ValueError:
                print(f"Row {index + 1}: Grade card table not found.")
                table_not_found += 1
                break

            except Exception as e:
                print(f"Network/Other error at {index + 1}: {e}")
                attempts += 1
                if attempts < max_attempts:
                    sleep_time = 30
                    print(f"Retrying in {sleep_time}s...")
                    time.sleep(sleep_time)
                else:
                    print(f"Max attempts reached. Skipping row {index + 1}.")
                    table_skipped += 1
                    break

    print("\n==== Scraper Complete ====")
    print(f"Total Tables: {total_table}")
    print(f"Tables Found and Scraped: {table_found}")
    print(f"Tables Not Found: {table_not_found}")
    print(f"Tables Skipped: {table_skipped}")
    return all_student_data


def main() -> None:
    df = read_csv_into_dataframe(INPUT_CSV)
    all_students_data = scrape_data(df)
    save_data(all_students_data)
    print("==== COMPLETE ====")


if __name__ == "__main__":
    main()