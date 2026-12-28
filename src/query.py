"""Count patients in the research store without revealing anyone.

A query is a list of criteria. Each criterion picks a set of patients, and the
result is how many patients are in all of the sets.

A count is refused when it is under ``MIN_COUNT``, or when dropping any one
criterion would change it by 1 to ``MIN_COUNT - 1`` patients. Without the second
rule, "everyone on drug A" minus "everyone on drug A with diagnosis B" could
single out one person. Both cases get the same answer, so the refusal does not
say which rule applied. ``memory.py`` adds a third rule, across queries.
"""

from typing import TYPE_CHECKING, Annotated, Literal, Union

import duckdb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .drug_names import generic_ingredients
from .privacy import MIN_GROUP, OLDEST_AGE, WITHHELD

if TYPE_CHECKING:
    from .memory import AnswerMemory

# The question in the brief: adults with type 2 diabetes whose HbA1c was above
# 5.7% after starting metformin.
RESEARCH_QUESTION = [
    {"type": "diagnosis", "code": "44054006"},
    {"type": "drug", "name": "metformin", "min_age_at_start": 18},
    {"type": "lab", "code": "4548-4", "above": 5.7, "after_first": "metformin"},
]

MIN_COUNT = MIN_GROUP
MAX_CRITERIA = 5

Code = Annotated[str, Field(min_length=1, max_length=40)]
DrugName = Annotated[str, Field(min_length=1, max_length=200)]
Age = Annotated[int, Field(ge=0, le=OLDEST_AGE)]
LabValue = Annotated[float, Field(allow_inf_nan=False)]


class _Criterion(BaseModel):
    # A misspelled option is an error, never silently ignored.
    model_config = ConfigDict(extra="forbid")


class Diagnosis(_Criterion):
    """Patients with this diagnosis at any date."""

    type: Literal["diagnosis"]
    code: Code


class Drug(_Criterion):
    """Patients prescribed this drug, optionally by age at the first prescription."""

    type: Literal["drug"]
    name: DrugName
    min_age_at_start: Age | None = None


class Lab(_Criterion):
    """Patients with at least one result strictly inside the limits.

    With ``after_first`` set to a drug, only results from a later day than the
    patient's first prescription of that drug count.
    """

    type: Literal["lab"]
    code: Code
    above: LabValue | None = None
    below: LabValue | None = None
    after_first: DrugName | None = None

    @model_validator(mode="after")
    def _limits_make_sense(self) -> "Lab":
        if self.above is not None and self.below is not None and self.above >= self.below:
            raise ValueError("'above' must be less than 'below'")
        return self


Criterion = Annotated[Union[Diagnosis, Drug, Lab], Field(discriminator="type")]


class CountQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criteria: list[Criterion] = Field(min_length=1, max_length=MAX_CRITERIA)


class Refused(Exception):
    """The count is not given."""

    def __init__(
        self,
        message: str = f"Refused: this count, alone or compared with another one, "
                       f"would describe fewer than {MIN_COUNT} patients.",
    ) -> None:
        super().__init__(message)


def count_patients(
    con: duckdb.DuckDBPyConnection,
    query: CountQuery,
    memory: "AnswerMemory | None" = None,
    visitor: str = "",
) -> int:
    """How many patients meet every criterion, or raise Refused.

    With a memory, the count is also compared with the visitor's earlier ones.
    """
    group = find_patients(con, query)
    if memory is not None:
        memory.check(visitor, group)
    return len(group)


def find_patients(con: duckdb.DuckDBPyConnection, query: CountQuery) -> set[str]:
    """The patients who meet every criterion, or raise Refused. Never sent out."""
    groups = [_matching_patients(con, criterion) for criterion in query.criteria]
    everyone = all_patients(con)
    group = everyone.intersection(*groups)
    if len(group) < MIN_COUNT:
        raise Refused
    for index in range(len(groups)):
        broader = everyone.intersection(*groups[:index], *groups[index + 1:])
        if 0 < len(broader) - len(group) < MIN_COUNT:
            raise Refused
    return group


def all_patients(con: duckdb.DuckDBPyConnection) -> set[str]:
    return _patients(con, "SELECT patient_id FROM patients")


def count_everyone(con: duckdb.DuckDBPyConnection) -> int:
    """All patients in the store, or raise Refused if there are too few."""
    total = len(all_patients(con))
    if total < MIN_COUNT:
        raise Refused
    return total


def _matching_patients(con: duckdb.DuckDBPyConnection, criterion: Criterion) -> set[str]:
    if isinstance(criterion, Diagnosis):
        return _patients(
            con, "SELECT DISTINCT patient_id FROM conditions WHERE code = ?", [criterion.code])

    if isinstance(criterion, Drug):
        return _patients(
            con,
            f"""
            SELECT patient_id FROM ({_FIRST_PRESCRIPTIONS})
            WHERE age >= $min_age
            """,
            {"drug": _ingredients(criterion.name), "min_age": criterion.min_age_at_start or 0},
        )

    sql = """
        SELECT DISTINCT o.patient_id FROM observations o
        WHERE o.code = $code AND o.value_number IS NOT NULL
          AND ($above IS NULL OR o.value_number > $above)
          AND ($below IS NULL OR o.value_number < $below)
    """
    limits = {"code": criterion.code, "above": criterion.above, "below": criterion.below}
    if criterion.after_first is None:
        return _patients(con, sql, limits)
    return _patients(
        con,
        f"""
        {sql} AND o.date > (
            SELECT first_date FROM ({_FIRST_PRESCRIPTIONS}) f
            WHERE f.patient_id = o.patient_id)
        """,
        limits | {"drug": _ingredients(criterion.after_first)},
    )


# Each patient's first prescription containing every listed ingredient.
_FIRST_PRESCRIPTIONS = """
    SELECT patient_id, min(start_date) AS first_date,
           arg_min(age_at_start, start_date) AS age
    FROM medications WHERE list_has_all(ingredients, $drug)
    GROUP BY patient_id
"""


def _ingredients(name: str) -> list[str]:
    """Accept any spelling the pipeline accepts, e.g. a brand or a full product."""
    ingredients = generic_ingredients(name)
    if WITHHELD in ingredients:
        raise Refused
    return ingredients


def _patients(con: duckdb.DuckDBPyConnection, sql: str, parameters=None) -> set[str]:
    return {row[0] for row in con.execute(sql, parameters).fetchall()}
