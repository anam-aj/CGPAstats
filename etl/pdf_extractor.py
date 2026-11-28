import os
from pathlib import Path

import pandas as pd
import pdfplumber
import requests

# Paths relative to project root (CGPAstats/)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_PDF_DIR = DATA_DIR / "raw_pdfs"
CSV_DIR = DATA_DIR / "students_data_csv"
TRANSFORMED_CSV_DIR = DATA_DIR / "transformed_students_data_csv"

# File paths for student rosters
STUDENTS_LIST = DATA_DIR / "student_data.csv"
STUDENTS_LIST_FINAL = DATA_DIR / "student_data_final.csv"

# Set TESTING = True for small dry-runs
TESTING = False
NUM_PAGES = 5
NUM_STUDENTS = 500


def save_df_to_csv(data_frame: pd.DataFrame, folder_path: Path, file_name: str) -> None:
    """Saves a pandas DataFrame to a headerless CSV file."""
    if data_frame is None:
        return
    os.makedirs(folder_path, exist_ok=True)
    csv_path = folder_path / f"{file_name}.csv"
    data_frame.to_csv(csv_path, index=False, header=False)
    print(f"Saved data to CSV: {csv_path}")


def extract_from_pdf(file_path: Path) -> pd.DataFrame | None:
    """Extracts table data from a multi-page PDF file into a single DataFrame."""
    print(f"\nExtracting data from PDF: {file_path}")

    if not file_path.exists():
        print(f"File not found: {file_path}")
        return None

    all_tables = []

    with pdfplumber.open(file_path) as pdf:
        for page_num, page in enumerate(pdf.pages):
            if TESTING and (page_num + 1) > NUM_PAGES:
                break
            tables = page.extract_tables()
            for table in tables:
                if table:
                    df = pd.DataFrame(table)
                    all_tables.append(df)
                    print(f"Extracted table from page {page_num + 1} with shape {df.shape}")
                else:
                    print(f"Page {page_num + 1}: No valid tables found")

    if all_tables:
        final_df = pd.concat(all_tables, ignore_index=True)
        print(f"Extraction complete from PDF: {file_path.name}")
        return final_df

    print(f"No tables extracted from {file_path.name}")
    return None


def transform_data_frame(
    data_frame: pd.DataFrame | None, col_indices: list[int]
) -> pd.DataFrame | None:
    """Slices specified columns, filters valid integer enrollments, cleans names, and deduplicates."""
    print("\nApplying Transformations...")

    if data_frame is None or data_frame.empty:
        print("Cannot transform empty DataFrame")
        return None

    sliced_df = data_frame.iloc[:, col_indices].copy()
    sliced_df.columns = range(sliced_df.shape[1])

    numeric_col = pd.to_numeric(sliced_df.iloc[:, 0], errors="coerce")
    sliced_df[0] = numeric_col
    integer_mask = sliced_df.iloc[:, 0].notna() & (numeric_col % 1 == 0)
    sliced_df = sliced_df[integer_mask].copy()

    # int64 avoids 32-bit overflow on 10-digit enrollment numbers
    sliced_df[0] = sliced_df.iloc[:, 0].astype("int64")
    sliced_df[1] = (
        sliced_df.iloc[:, 1]
        .fillna("")
        .astype(str)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
        .str.upper()
    )

    sliced_df = sliced_df.drop_duplicates(subset=[0], keep="first")
    sliced_df = sliced_df.sort_values(
        by=1,
        ascending=True,
        kind="mergesort",
        ignore_index=True,
    )

    print("Transformation complete.")
    return sliced_df


def get_student_data(files_and_columns: dict[str, list[int]]) -> None:
    """Iterates over schedule PDFs, extracts and cleans rosters, and saves consolidated CSV."""
    print("Starting PDF processing pipeline...")
    transformed_data_frames = []

    for pdf_file_name, col_indices in files_and_columns.items():
        try:
            pdf_path = RAW_PDF_DIR / pdf_file_name
            data_df = extract_from_pdf(pdf_path)
            if data_df is None:
                continue

            stem = Path(pdf_file_name).stem
            save_df_to_csv(data_df, CSV_DIR, stem)

            transformed_df = transform_data_frame(data_df, col_indices)
            if transformed_df is None:
                continue

            save_df_to_csv(transformed_df, TRANSFORMED_CSV_DIR, stem)
            transformed_data_frames.append(transformed_df)

        except Exception as e:
            print(f"Error during extraction of {pdf_file_name}: {e}")

    if transformed_data_frames:
        print("\nCombining data from all PDFs...")
        final_df = pd.concat(transformed_data_frames, ignore_index=True)
        transformed_final_df = transform_data_frame(final_df, [0, 1])
        os.makedirs(DATA_DIR, exist_ok=True)
        transformed_final_df.to_csv(STUDENTS_LIST, index=False, header=False)
        print(f"Extraction Complete, data saved as {STUDENTS_LIST}")


def read_csv_into_dataframe(file_path: Path) -> pd.DataFrame:
    columns = ["Enrollment Number", "Name"]
    data_frame = pd.read_csv(file_path, header=None, names=columns)
    print(f"Read {data_frame.shape[0]} rows and {data_frame.shape[1]} columns from {file_path}")
    return data_frame


def add_grade_card_link_and_programme_code(file_path: Path) -> None:
    """Resolves valid IGNOU grade card URLs and programme codes for each enrollment number."""
    student_df = read_csv_into_dataframe(file_path)
    student_df["Grade Card Link"] = ""
    student_df["Programme Name"] = ""

    courses = ["BCA_NEWOL", "BCA", "BCAOL", "BCA_NEW"]
    number_of_students = student_df.shape[0]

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

    for rows, (idx, enrollment_number) in enumerate(
        student_df["Enrollment Number"].items(), start=1
    ):
        if TESTING and rows > NUM_STUDENTS:
            break
        link_found = False

        for course in courses:
            grade_card_link = (
                f"https://gradecard.ignou.ac.in/view_gradecard.aspx"
                f"?eno={enrollment_number}&prog={course}&type=1"
            )
            try:
                response = scraper_session.get(grade_card_link, timeout=15)
                response.raise_for_status()
                if "ctl00_ContentPlaceHolder1_gvDetail" in response.text:
                    student_df.at[idx, "Grade Card Link"] = grade_card_link
                    student_df.at[idx, "Programme Name"] = course
                    print(f"[{idx + 1}/{number_of_students}] Valid link found: {enrollment_number} ({course})")
                    link_found = True
                    break
            except Exception as e:
                print(f"Network/Other error for {enrollment_number} ({course}): {e}")

        if not link_found:
            print(f"[{idx + 1}/{number_of_students}] No valid link found for {enrollment_number}")

    student_df.to_csv(STUDENTS_LIST_FINAL, index=False, header=False)
    print(f"\nFinal list containing links saved as {STUDENTS_LIST_FINAL}")


def main() -> None:
    files_and_columns = {
        "practical_exam_Schedule_1st_Sem_Dec_2024_WRONG.pdf": [2, 3],
        "practical_exam_Schedule_1st_Sem_Dec_2024.pdf": [0, 1],
        "practical_exam_Schedule_2nd_Sem_June_2025.pdf": [1, 2],
        "practical_exam_Schedule_3rd_Sem_Dec_2025.pdf": [1, 2],
        "practical_exam_Schedule_4th_Sem_June_2026.pdf": [1, 2],
    }
    get_student_data(files_and_columns)
    add_grade_card_link_and_programme_code(STUDENTS_LIST)


if __name__ == "__main__":
    main()