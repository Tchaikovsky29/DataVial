"""Tests for the memory of earlier answers, which stops answers being compared."""

import duckdb
import pytest
from fastapi.testclient import TestClient

from src.api import create_app
from src.attack import SWEEPS, exposed_pairs
from src.memory import AnswerMemory
from src.query import RESEARCH_QUESTION, Refused, all_patients

from .conftest import CONDITION, MEDICATION, OBSERVATION, people
from .test_api import each

EVERYONE = [f"p{n}" for n in range(100)]


def group(start, stop):
    return set(EVERYONE[start:stop])


@pytest.fixture
def store(build, tmp_path):
    """60 patients on metformin; each one's HbA1c is a tenth above the last one's."""
    build(
        patients=people(80),
        conditions=each(CONDITION, range(70)),
        medications=each(MEDICATION, range(60)),
        observations=[OBSERVATION | {"PATIENT": f"p{n}", "VALUE": str(4 + n / 10)}
                      for n in range(60)],
    ).close()
    return tmp_path / "out" / "research.duckdb"


def above(limit):
    return {"criteria": [{"type": "lab", "code": "4548-4", "above": limit}]}


@pytest.mark.parametrize("second, refused", [
    (group(0, 50), False),   # the same group again
    (group(0, 49), True),    # one fewer
    (group(0, 59), True),    # nine more
    (group(0, 60), False),   # ten more
    (group(4, 54), True),    # same size, but eight people differ
    (group(5, 55), False),   # same size, and ten people differ
])
def test_answer_close_to_an_earlier_one_is_refused(second, refused):
    memory = AnswerMemory(EVERYONE)
    memory.check("a", group(0, 50))
    if refused:
        with pytest.raises(Refused):
            memory.check("a", second)
    else:
        memory.check("a", second)


def test_a_refused_answer_is_not_remembered():
    memory = AnswerMemory(EVERYONE)
    memory.check("a", group(0, 50))
    with pytest.raises(Refused):
        memory.check("a", group(0, 45))
    memory.check("a", group(0, 40))


def test_answers_are_limited(monkeypatch):
    monkeypatch.setattr("src.memory.MAX_ANSWERS", 2)
    memory = AnswerMemory(EVERYONE)
    memory.check("a", group(0, 20))
    memory.check("a", group(0, 40))
    with pytest.raises(Refused, match="limit"):
        memory.check("a", group(0, 60))
    memory.check("a", group(0, 20))


def test_everyone_shares_one_memory_by_default(store):
    app = create_app(store)
    assert TestClient(app).post("/count", json=above(7)).status_code == 200
    assert TestClient(app).post("/count", json=above(7.3)).status_code == 403


def test_separate_visitors_do_not_block_each_other(store):
    app = create_app(store, separate_visitors=True)
    first, second = TestClient(app), TestClient(app)
    first.get("/")  # opening a page is enough to be recognised afterwards
    assert first.post("/count", json=above(7)).status_code == 200
    assert first.post("/count", json=above(7.3)).status_code == 403
    assert second.post("/count", json=above(7.3)).status_code == 200


def test_research_question_is_answered_whatever_was_asked_first(store):
    client = TestClient(create_app(store))
    nearby = [*RESEARCH_QUESTION[:2], RESEARCH_QUESTION[2] | {"above": 5.8}]
    assert client.post("/count", json={"criteria": nearby}).status_code == 403
    assert client.post("/count", json={"criteria": RESEARCH_QUESTION}).status_code == 200


def test_attack_works_without_memory_and_fails_with_it(store):
    sweep = SWEEPS["HbA1c limit, 3.0 to 9.9"]
    with duckdb.connect(str(store), read_only=True) as con:
        assert exposed_pairs(con, sweep, None)[1]
        answered, exposed = exposed_pairs(con, sweep, AnswerMemory(all_patients(con)))
    assert answered > 1 and exposed == []
