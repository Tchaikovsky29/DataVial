"""Ingestion tests on small made-up folders, one bad input at a time."""

import duckdb
import pytest

from src.ingest import IngestError, ingest, rejection_summary, row_counts

from .conftest import OBSERVATION, PATIENT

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


def test_unreadable_file_gives_a_clear_error_without_source_values(tmp_path, load):
    load()
    with (tmp_path / "patients.csv").open("ab") as handle:  # the file uses \r\n
        handle.write(b"p2,1960-05-01,,999-00-0002" + b"," * 21 + b"\np3\n")
    with pytest.raises(IngestError, match="patients.csv cannot be read") as error:
        ingest(duckdb.connect(), tmp_path)
    assert "999-00-0002" not in str(error.value)
