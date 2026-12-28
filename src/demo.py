"""Demo: python -m src.demo --data <folder>

1. Runs the pipeline and answers the research question.
2. Adds bad rows to a temporary copy of the data, runs again, and shows what
   happened to each one and that the answer has not moved.
3. Sends the query API requests that try to single people out.

The source folder is never changed, and the copy is deleted at the end.
"""

import argparse
import csv
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import duckdb
from fastapi.testclient import TestClient

from .api import create_app
from .ingest import IngestError
from .pipeline import run_pipeline
from .privacy import PrivacyError
from .schema import ALL_TABLES, OBSERVATIONS

RESEARCH_QUESTION = [
    {"type": "diagnosis", "code": "44054006"},
    {"type": "drug", "name": "metformin", "min_age_at_start": 18},
    {"type": "lab", "code": "4548-4", "above": 5.7, "after_first": "metformin"},
]


@dataclass(frozen=True)
class BadRow:
    title: str
    changes: dict[str, str]
    # The rejection reason, or None when the row is repaired and kept.
    expected: str | None


BAD_ROWS = [
    BadRow("HbA1c of 48 labelled %, but really mmol/mol", {"VALUE": "48"}, "implausible_value"),
    BadRow("HbA1c in mg/dL, a unit it is never reported in", {"UNITS": "mg/dL"}, "unexpected_unit"),
    BadRow("HbA1c with no unit", {"UNITS": ""}, "unexpected_unit"),
    BadRow("HbA1c of 'high'", {"VALUE": "high"}, "non_numeric_value"),
    BadRow("Impossible date, 30 February", {"DATE": "2021-02-30T09:00:00Z"}, "invalid_date"),
    BadRow("Date in the year 2999", {"DATE": "2999-01-01T09:00:00Z"}, "date_in_future"),
    BadRow("Dated before the patient was born", {"DATE": "1800-01-01T09:00:00Z"}, "before_birth"),
    BadRow("Patient who is not in patients.csv", {"PATIENT": "not-a-patient"}, "unknown_patient"),
    BadRow("HbA1c of 35 mmol/mol, which is a normal 5.35%",
           {"VALUE": "35", "UNITS": "mmol/mol"}, None),
]

QUERIES = [
    ("A drug only a few patients take", [{"type": "drug", "name": "liraglutide"}]),
    ("Subtraction, step 1: patients on nicotine patches", [{"type": "drug", "name": "nicotine"}]),
    ("Subtraction, step 2: those who also have 'Smokes tobacco daily'",
     [{"type": "drug", "name": "nicotine"}, {"type": "diagnosis", "code": "449868002"}]),
    ("Asking for one patient by ID", [{"type": "patient", "id": "P-000"}]),
]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src.demo")
    parser.add_argument("--data", type=Path, required=True,
                        help="folder holding the four source CSV files")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="datavial-demo-") as folder:
        try:
            passed = run_demo(args.data, Path(folder))
        except (IngestError, PrivacyError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
    print("\nAll checks passed." if passed else "\nSOME CHECKS FAILED.")
    return 0 if passed else 1


def run_demo(data: Path, folder: Path) -> bool:
    _heading("1. The research question")
    private_store, research_store = run_pipeline(data, folder / "work", folder / "output")
    clean_client = TestClient(create_app(research_store))
    before = _ask(clean_client, RESEARCH_QUESTION)
    print(f"Adults with type 2 diabetes and an HbA1c above 5.7% after starting metformin:\n  {before}")

    _heading("2. Bad rows added to a copy of the data")
    template = _hba1c_that_would_change_the_answer(private_store)
    if template is None:
        print("Skipped: no patient in this folder could change the answer.")
        passed = True
    else:
        bad_data = folder / "bad-data"
        first_row = _copy_with_bad_rows(data, bad_data, template, private_store)
        bad_private, bad_research = run_pipeline(bad_data, folder / "bad-work", folder / "bad-output")
        passed = _show_bad_rows(bad_private, first_row)
        after = _ask(TestClient(create_app(bad_research)), RESEARCH_QUESTION)
        print(f"\nThe rows use a patient who meets every rule except having a high HbA1c, so"
              f"\nwrongly trusting one, such as the 48, would change the answer.\n  Answer before: {before}\n  Answer after:  {after}")
        passed = passed and before == after

    _heading("3. Queries that try to single people out")
    for title, criteria in QUERIES:
        print(f"{title}\n  {_ask(clean_client, criteria)}")
    return passed


def _hba1c_that_would_change_the_answer(private_store: Path) -> dict[str, str] | None:
    """A high HbA1c for someone who meets every other part of the question."""
    with duckdb.connect(str(private_store), read_only=True) as con:
        row = con.execute(
            """
            WITH starts AS (
                SELECT patient_id, min(start_date) AS first_date FROM clean.medications
                WHERE list_contains(ingredients, 'metformin') GROUP BY patient_id
            )
            SELECT s.patient_id, s.first_date + 1
            FROM starts s JOIN clean.patients p USING (patient_id)
            WHERE s.first_date >= p.birth_date + INTERVAL 18 YEAR
              AND s.first_date < current_date - 1
              AND EXISTS (SELECT 1 FROM clean.conditions c
                          WHERE c.patient_id = s.patient_id AND c.code = '44054006')
              AND NOT EXISTS (SELECT 1 FROM clean.observations o
                              WHERE o.patient_id = s.patient_id AND o.code = '4548-4'
                                AND o.value_number > 5.7 AND o.date > s.first_date)
            ORDER BY s.patient_id LIMIT 1
            """
        ).fetchone()
    if row is None:
        return None
    patient_id, day = row
    return {"DATE": f"{day}T09:00:00Z", "PATIENT": patient_id, "CODE": "4548-4",
            "DESCRIPTION": "Hemoglobin A1c/Hemoglobin.total in Blood",
            "VALUE": "9.0", "UNITS": "%", "TYPE": "numeric"}


def _copy_with_bad_rows(
    data: Path, target: Path, template: dict[str, str], private_store: Path
) -> int:
    """Copy the data, append the bad rows, and return the first one's row number."""
    target.mkdir()
    for table in ALL_TABLES:
        shutil.copyfile(data / table.filename, target / table.filename)
    path = target / OBSERVATIONS.filename
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle))
    with path.open("rb") as handle:
        line_ending = "\r\n" if handle.readline().endswith(b"\r\n") else "\n"
        handle.seek(-1, 2)
        ends_with_newline = handle.read() == b"\n"
    with path.open("a", encoding="utf-8", newline="") as handle:
        if not ends_with_newline:
            handle.write(line_ending)
        writer = csv.DictWriter(handle, header, restval="", lineterminator=line_ending)
        writer.writerows(template | bad.changes for bad in BAD_ROWS)
    with duckdb.connect(str(private_store), read_only=True) as con:
        return con.execute("SELECT count(*) + 1 FROM raw.observations").fetchone()[0]


def _show_bad_rows(private_store: Path, first_row: int) -> bool:
    passed = True
    with duckdb.connect(str(private_store), read_only=True) as con:
        for row_number, bad in enumerate(BAD_ROWS, start=first_row):
            rejected = con.execute(
                "SELECT reason FROM audit.rejections WHERE table_name = 'observations' "
                "AND row_kind = 'record' AND row_number = ?", [row_number]).fetchone()
            kept = con.execute(
                "SELECT value_number, unit FROM clean.observations WHERE source_row = ?",
                [row_number]).fetchone()
            if rejected:
                outcome = f"rejected: {rejected[0]}"
            else:
                outcome = f"kept as {kept[0]:g} {kept[1]}" if kept else "LOST"
            as_expected = (rejected[0] if rejected else None) == bad.expected and (
                bool(rejected) != bool(kept))
            passed = passed and as_expected
            print(f"  {'ok  ' if as_expected else 'FAIL'}  {bad.title:<50} {outcome}")
    return passed


def _ask(client: TestClient, criteria: list[dict]) -> str:
    response = client.post("/count", json={"criteria": criteria})
    if response.status_code == 200:
        return f"{response.json()['patients']} patients"
    if response.status_code == 403:
        return response.json()["detail"]
    return f"Invalid query ({response.status_code}): {response.json()['detail'][0]['msg']}"


def _heading(text: str) -> None:
    print(f"\n{text}\n{'-' * len(text)}")


if __name__ == "__main__":
    sys.exit(main())
