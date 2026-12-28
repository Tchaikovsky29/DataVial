"""Expected layout of the four source files."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[str, ...]
    # A row without these cannot be used for any query, so it is rejected.
    required: tuple[str, ...]
    # The date that places the record in time.
    date_column: str

    @property
    def filename(self) -> str:
        return f"{self.name}.csv"


PATIENTS = Table(
    name="patients",
    columns=(
        "Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "PREFIX",
        "FIRST", "LAST", "SUFFIX", "MAIDEN", "MARITAL", "RACE", "ETHNICITY",
        "GENDER", "BIRTHPLACE", "ADDRESS", "CITY", "STATE", "COUNTY", "ZIP",
        "LAT", "LON", "HEALTHCARE_EXPENSES", "HEALTHCARE_COVERAGE",
    ),
    required=("Id", "BIRTHDATE"),
    date_column="BIRTHDATE",
)
CONDITIONS = Table(
    name="conditions",
    columns=("START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"),
    required=("PATIENT", "START", "CODE"),
    date_column="START",
)
MEDICATIONS = Table(
    name="medications",
    columns=(
        "START", "STOP", "PATIENT", "PAYER", "ENCOUNTER", "CODE", "DESCRIPTION",
        "BASE_COST", "PAYER_COVERAGE", "DISPENSES", "TOTALCOST", "REASONCODE",
        "REASONDESCRIPTION",
    ),
    required=("PATIENT", "START", "CODE", "DESCRIPTION"),
    date_column="START",
)
OBSERVATIONS = Table(
    name="observations",
    columns=(
        "DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS",
        "TYPE",
    ),
    required=("PATIENT", "DATE", "CODE", "VALUE"),
    date_column="DATE",
)

EVENT_TABLES = (CONDITIONS, MEDICATIONS, OBSERVATIONS)
ALL_TABLES = (PATIENTS, *EVENT_TABLES)
