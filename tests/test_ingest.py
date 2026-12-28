"""Ingestion tests on small made-up folders, one bad input at a time."""

import csv

import duckdb
import pytest

from src.ingest import IngestError, ingest, rejection_summary, row_counts
from src.schema import ALL_TABLES

PATIENT = {"Id": "p1", "BIRTHDATE": "1960-05-01", "FIRST": "Secretname", "SSN": "999-00-0001"}
CONDITION = {"PATIENT": "p1", "START": "2001-01-01", "CODE": "44054006", "DESCRIPTION": "Diabetes"}
MEDICATION = {"PATIENT": "p1", "START": "2002-01-01T10:00:00Z", "CODE": "860975",
              "DESCRIPTION": "Metformin"}
OBSERVATION = {"PATIENT": "p1", "DATE": "2003-01-01T10:00:00Z", "CODE": "4548-4",
               "VALUE": "6.1", "UNITS": "%", "TYPE": "numeric"}


@pytest.fixture
def load(tmp_path):
    """Write the four files, with optional replacement rows, and ingest them."""

    def _load(extra_text=None, **rows):
        defaults = {"patients": [PATIENT], "conditions": [CONDITION],
                    "medications": [MEDICATION], "observations": [OBSERVATION]}
        for table in ALL_TABLES:
            with (tmp_path / table.filename).open("w", newline="") as handle:
                writer = csv.DictWriter(handle, table.columns, restval="")
                writer.writeheader()
                writer.writerows((defaults | rows)[table.name])
                handle.write((extra_text or {}).get(table.name, ""))
        con = duckdb.connect()
        ingest(con, tmp_path)
        return con

    return _load


def test_clean_folder_has_no_rejections(load):
    con = load()
    assert rejection_summary(con) == []
    assert all(read == accepted == 1 for _, read, _, accepted in row_counts(con))


@pytest.mark.parametrize("change, reason, detail", [
    ({"PATIENT": "nobody"}, "unknown_patient", "PATIENT"),
    ({"PATIENT": ""}, "missing_required_value", "PATIENT"),
    ({"VALUE": " "}, "missing_required_value", "VALUE"),
    ({"DATE": "2021-02-30T10:00:00Z"}, "invalid_date", "DATE"),
    ({"DATE": "2021-02-03T25:00:00Z"}, "invalid_date", "DATE"),
    ({"DATE": "03/02/2021"}, "invalid_date", "DATE"),
    ({"DATE": "2999-01-01T10:00:00Z"}, "date_in_future", "DATE"),
    ({"DATE": "1950-01-01T10:00:00Z"}, "before_birth", "DATE"),
    ({"VALUE": "high"}, "non_numeric_value", "VALUE"),
    ({"VALUE": "NaN"}, "non_numeric_value", "VALUE"),
])
def test_bad_observation_is_rejected_with_reason(load, change, reason, detail):
    con = load(observations=[OBSERVATION, OBSERVATION | change])
    assert rejection_summary(con) == [("observations", reason, detail, 1)]
    assert con.execute("SELECT row_number FROM audit.rejections").fetchall() == [(2,)]


def test_only_exact_duplicates_are_removed(load):
    con = load(observations=[OBSERVATION, OBSERVATION, OBSERVATION | {"VALUE": "6.2"}])
    assert rejection_summary(con) == [("observations", "exact_duplicate", None, 1)]


def test_conflicting_patient_rows_and_their_events_are_rejected(load):
    con = load(patients=[PATIENT, PATIENT | {"BIRTHDATE": "1999-01-01"}])
    reasons = {(table, reason): count for table, reason, _, count in rejection_summary(con)}
    assert reasons == {
        ("patients", "conflicting_patient_id"): 2,
        ("conditions", "patient_was_rejected"): 1,
        ("medications", "patient_was_rejected"): 1,
        ("observations", "patient_was_rejected"): 1,
    }


def test_malformed_line_is_logged_and_the_rest_still_loads(load):
    con = load(extra_text={"conditions": "2001-01-01,only,three\r\n"})
    assert [(t, r, n) for t, r, _, n in rejection_summary(con)] == [
        ("conditions", "malformed_line", 1)]
    assert ("conditions", 2, 1, 1) in row_counts(con)


def test_date_with_offset_keeps_the_calendar_date_as_written(load):
    # In UTC this is the day before the birth date; as written it is the same day.
    con = load(observations=[OBSERVATION | {"DATE": "1960-05-01T01:00:00+05:30"}])
    assert rejection_summary(con) == []


def test_rejection_log_never_contains_source_values(load):
    con = load(patients=[PATIENT, PATIENT | {"BIRTHDATE": "bad"}],
               extra_text={"patients": "p9,Secretname,999-00-0001\r\n"})
    log = str(con.execute("SELECT * FROM audit.rejections").fetchall())
    assert "malformed_line" in log and "invalid_date" in log
    for value in ("Secretname", "999-00-0001", "p9", "bad"):
        assert value not in log


def test_missing_column_stops_the_run(tmp_path, load):
    load()
    (tmp_path / "conditions.csv").write_text("START,STOP\n")
    with pytest.raises(IngestError, match="PATIENT"):
        ingest(duckdb.connect(), tmp_path)
