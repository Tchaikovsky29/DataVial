"""Query API tests: right counts, and refusals for queries that isolate people."""

import pytest
from fastapi.testclient import TestClient

from src.api import create_app

from .conftest import CONDITION, MEDICATION, OBSERVATION, people

DIABETES = {"type": "diagnosis", "code": "44054006"}
METFORMIN = {"type": "drug", "name": "metformin"}
HIGH_HBA1C = {"type": "lab", "code": "4548-4", "above": 5.7}
RESEARCH_QUESTION = [
    DIABETES,
    METFORMIN | {"min_age_at_start": 18},
    HIGH_HBA1C | {"after_first": "metformin"},
]


@pytest.fixture
def ask(build, tmp_path):
    """Build a store from the given rows and return a function that queries it."""

    def _ask(**rows):
        build(**rows).close()
        client = TestClient(create_app(tmp_path / "out" / "research.duckdb"))
        return lambda *criteria: client.post("/count", json={"criteria": list(criteria)})

    return _ask


def each(row, patients, **changes):
    return [row | {"PATIENT": f"p{n}"} | changes for n in patients]


def test_research_question_applies_every_rule(ask):
    # 60 patients in groups of 10; only the first group meets every rule.
    groups = [range(start, start + 10) for start in range(0, 60, 10)]
    ok, child, no_diabetes, same_day, at_limit, early = groups
    patients = people(60)
    for n in child:
        patients[n]["BIRTHDATE"] = "1984-01-02"  # turns 18 the day after starting
    ask_count = ask(
        patients=patients,
        conditions=each(CONDITION, [n for n in range(60) if n not in no_diabetes]),
        medications=each(MEDICATION, range(60)),
        observations=[
            *each(OBSERVATION, [*ok, *child, *no_diabetes]),
            *each(OBSERVATION, same_day, DATE="2002-01-01T23:59:00Z"),
            *each(OBSERVATION, at_limit, VALUE="5.7"),
            *each(OBSERVATION, early, DATE="2001-06-01T10:00:00Z"),
        ],
    )
    assert ask_count(*RESEARCH_QUESTION).json() == {"patients": 10}


@pytest.mark.parametrize("matching, status", [(0, 403), (1, 403), (9, 403), (10, 200)])
def test_counts_under_ten_are_refused(ask, matching, status):
    response = ask(patients=people(40), conditions=each(CONDITION, range(matching)))(DIABETES)
    assert response.status_code == status


@pytest.mark.parametrize("left_out, status", [(0, 200), (1, 403), (9, 403), (10, 200)])
def test_count_that_isolates_people_by_subtraction_is_refused(ask, left_out, status):
    ask_count = ask(
        patients=people(60),
        medications=each(MEDICATION, range(30)),
        conditions=each(CONDITION, range(30 - left_out), CODE="38341003"),
    )
    hypertension = {"type": "diagnosis", "code": "38341003"}
    assert ask_count(METFORMIN, hypertension).status_code == status
    assert ask_count(METFORMIN).status_code == 200


def test_count_that_isolates_people_left_out_of_everyone_is_refused(ask):
    ask_count = ask(patients=people(30), conditions=each(CONDITION, range(29)))
    assert ask_count(DIABETES).status_code == 403


def test_every_refusal_looks_the_same(ask):
    ask_count = ask(patients=people(30), conditions=each(CONDITION, range(29)))
    by_subtraction = ask_count(DIABETES)
    too_few = ask_count({"type": "diagnosis", "code": "no-such-code"})
    hidden_name = ask_count({"type": "drug", "name": "withheld"})
    assert by_subtraction.json() == too_few.json() == hidden_name.json()


@pytest.mark.parametrize("name", ["Metformin", "metformin hydrochloride 500 MG Oral Tablet"])
def test_drug_name_can_be_written_as_a_product(ask, name):
    ask_count = ask(patients=people(30), medications=each(MEDICATION, range(15)))
    assert ask_count({"type": "drug", "name": name}).json() == {"patients": 15}


@pytest.mark.parametrize("criteria", [
    [],
    [{"type": "patient", "id": "P-1"}],
    [DIABETES | {"patient_id": "P-1"}],
    [HIGH_HBA1C | {"above": "high"}],
    [HIGH_HBA1C | {"below": 5}],
    [METFORMIN | {"min_age_at_start": -1}],
    [DIABETES] * 6,
])
def test_invalid_query_is_rejected(ask, criteria):
    assert ask()(*criteria).status_code == 422


def test_sql_in_a_value_is_only_text(ask):
    ask_count = ask(patients=people(30), conditions=each(CONDITION, range(15)))
    assert ask_count(DIABETES | {"code": "x' OR '1'='1"}).status_code == 403


def test_lab_tests_list_their_unit(build, tmp_path):
    rows = each(OBSERVATION, range(10), UNITS="mmol/mol", VALUE="48", DESCRIPTION="HbA1c")
    build(patients=people(10), observations=rows).close()
    client = TestClient(create_app(tmp_path / "out" / "research.duckdb"))
    assert client.get("/codes/observation").json() == [
        {"code": "4548-4", "description": "HbA1c", "unit": "%"}]


def test_web_page_is_served_without_hiding_the_api(ask, tmp_path):
    ask()
    client = TestClient(create_app(tmp_path / "out" / "research.duckdb"))
    assert "<title>DataVial</title>" in client.get("/").text
    assert "<title>Try it | DataVial</title>" in client.get("/try").text
    assert "<title>Follow the data | DataVial</title>" in client.get("/pipeline").text
    assert client.get("/drugs").json() == []


@pytest.mark.parametrize("count, status", [(9, 403), (10, 200)])
def test_total_follows_the_same_limit(ask, tmp_path, count, status):
    ask(patients=people(count), conditions=[], medications=[], observations=[])
    client = TestClient(create_app(tmp_path / "out" / "research.duckdb"))
    assert client.get("/total").status_code == status
