"""Privacy tests: what the research store holds, and what it must never hold."""

import duckdb
import pytest

from src.normalize import normalize
from src.privacy import (
    PrivacyError, load_or_create_key, publish, research_id, shift_days,
)

from .conftest import CONDITION, MEDICATION, OBSERVATION, PATIENT

KEY = b"k" * 32
SMOKER = OBSERVATION | {"CODE": "72166-2", "TYPE": "text", "UNITS": ""}


@pytest.fixture
def build(load, tmp_path):
    """Run every stage and open the research store."""

    def _build(key=KEY, **rows):
        con = load(**rows)
        normalize(con)
        target = tmp_path / "out" / "research.duckdb"
        publish(con, key, target)
        return duckdb.connect(str(target), read_only=True)

    return _build


def people(count, **changes):
    return [PATIENT | {"Id": f"p{n}", "SSN": f"999-00-{n:04}"} | changes for n in range(count)]


def one(con, sql):
    return con.execute(sql).fetchone()


def everything(con):
    tables = [row[0] for row in con.execute("SHOW TABLES").fetchall()]
    return str([con.execute(f"SELECT * FROM {table}").fetchall() for table in tables])


def test_made_up_ids_are_stable_and_need_the_key():
    assert research_id(KEY, "p1") == research_id(KEY, "p1")
    assert research_id(KEY, "p1") != research_id(b"x" * 32, "p1")
    assert research_id(KEY, "p1") != research_id(KEY, "p2")


def test_key_is_created_once_and_private(tmp_path):
    path = tmp_path / "secret.key"
    key = load_or_create_key(path)
    assert load_or_create_key(path) == key
    assert path.stat().st_mode & 0o077 == 0


def test_damaged_key_is_refused(tmp_path):
    (tmp_path / "secret.key").write_bytes(b"short")
    with pytest.raises(PrivacyError):
        load_or_create_key(tmp_path / "secret.key")


def test_no_identifiers_or_source_positions_in_store(build):
    con = build(patients=[PATIENT | {"LAST": "Hiddenname", "ADDRESS": "12 Hidden Street"}])
    text = everything(con)
    for value in ("p1'", "Secretname", "Hiddenname", "12 Hidden Street", "999-00-0001"):
        assert value not in text
    columns = {row[0] for row in con.execute("SELECT column_name FROM duckdb_columns()").fetchall()}
    assert not columns & {"source_row", "birth_date", "encounter"}


def test_all_dates_of_a_patient_move_by_the_same_amount(build):
    con = build(patients=[PATIENT | {"DEATHDATE": "2010-01-01"}])
    shifts = one(con, """
        SELECT DATE '2010-01-01' - (SELECT death_date FROM patients),
               DATE '2001-01-01' - (SELECT start_date FROM conditions),
               DATE '2002-01-01' - (SELECT start_date FROM medications),
               DATE '2003-01-01' - (SELECT date FROM observations)""")
    assert set(shifts) == {shift_days(KEY, "p1")}


@pytest.mark.parametrize("start, age", [
    ("1978-04-30", 17), ("1978-05-01", 18), ("1960-05-01", 0),
])
def test_age_is_exact_on_the_real_date(build, start, age):
    con = build(medications=[MEDICATION | {"START": f"{start}T00:00:00Z"}])
    assert one(con, "SELECT age_at_start FROM medications") == (age,)


def test_ages_over_90_are_grouped(build):
    con = build(patients=[PATIENT | {"BIRTHDATE": "1900-01-01"}])
    assert one(con, "SELECT age_at_date FROM observations") == (90,)


@pytest.mark.parametrize("count, race", [(9, "withheld"), (10, "white")])
def test_small_demographic_groups_are_withheld(build, count, race):
    group = people(count, RACE="white", ETHNICITY="hispanic", GENDER="F")
    con = build(patients=[PATIENT, *group[2:], group[0], group[1] | {"Id": "p99"}])
    assert one(con, "SELECT DISTINCT race FROM patients WHERE gender = 'F'") == (race,)


@pytest.mark.parametrize("count, text", [(9, "withheld"), (10, "Never smoker")])
def test_rare_text_is_withheld(build, count, text):
    rows = [SMOKER | {"PATIENT": f"p{n}", "VALUE": "Never smoker"} for n in range(count)]
    con = build(patients=people(10), observations=rows)
    assert con.execute("SELECT DISTINCT value_text FROM observations").fetchall() == [(text,)]


def test_name_typed_into_free_text_does_not_get_out(build):
    con = build(
        conditions=[CONDITION | {"DESCRIPTION": "Diabetes, Secretname"}],
        medications=[MEDICATION | {"DESCRIPTION": "Secretname special tablet"}],
        observations=[SMOKER | {"VALUE": "Secretname smokes"}],
    )
    assert "secretname" not in everything(con).lower()


def test_identifier_in_a_code_blocks_publishing(build, tmp_path):
    with pytest.raises(PrivacyError, match="conditions.code"):
        build(conditions=[CONDITION | {"CODE": "999-00-0001"}])
    assert list((tmp_path / "out").iterdir()) == []
