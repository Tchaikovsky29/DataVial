"""A small made-up source folder that tests can alter one row at a time."""

import csv

import duckdb
import pytest

from src.ingest import ingest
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
