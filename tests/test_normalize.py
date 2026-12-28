"""Normalization tests: drug names, units, dates and what gets removed."""

import pytest

from src.drug_names import generic_ingredients, is_recognised
from src.ingest import rejection_summary
from src.normalize import change_summary, normalize

from .conftest import CONDITION, MEDICATION, OBSERVATION, PATIENT

GLOBULIN = OBSERVATION | {"CODE": "10834-0", "UNITS": "g/L"}


def changes(con):
    return {(table, rule): count for table, rule, count in change_summary(con) if count}


@pytest.mark.parametrize("description, expected", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", ["metformin"]),
    ("sitagliptin 50 MG / metformin hydrochloride 1000 MG Oral Tablet",
     ["metformin", "sitagliptin"]),
    ("Acetaminophen/Hydrocodone", ["acetaminophen", "hydrocodone"]),
    ("oxyCODONE Hydrochloride 5 MG Oral Tablet", ["oxycodone"]),
    ("NDA020503 200 ACTUAT Albuterol 0.09 MG/ACTUAT Metered Dose Inhaler", ["albuterol"]),
    ("Insulin Lispro 100 UNT/ML Injectable Solution [Humalog]", ["insulin lispro"]),
    ("Vitamin B 12 5 MG/ML Injectable Solution", ["vitamin b 12"]),
    ("Sodium Chloride 9 MG/ML Injectable Solution", ["sodium chloride"]),
    ("ferrous sulfate 325 MG Oral Tablet", ["ferrous sulfate"]),
    ("24hr nicotine transdermal patch", ["nicotine"]),
    ("Mirena 52 MG Intrauterine System", ["levonorgestrel"]),
])
def test_generic_ingredients(description, expected):
    assert generic_ingredients(description) == expected


def test_unlisted_brand_is_flagged(load):
    assert not is_recognised(generic_ingredients("Newbrand 28 Day Pack"))
    con = load(medications=[MEDICATION | {"DESCRIPTION": "Newbrand 28 Day Pack"}])
    normalize(con)
    assert changes(con)[("medications", "flagged_unrecognised_drug_name")] == 1


@pytest.mark.parametrize("row, value, unit", [
    (OBSERVATION, 6.1, "%"),
    (OBSERVATION | {"VALUE": "48", "UNITS": "mmol/mol"}, 6.543, "%"),
    (OBSERVATION | {"CODE": "2339-0", "VALUE": "5", "UNITS": "mmol/L"}, 90.08, "mg/dL"),
    (GLOBULIN | {"VALUE": "2.7"}, 2.7, "g/dL"),
    (GLOBULIN | {"VALUE": "27"}, 2.7, "g/dL"),
    (OBSERVATION | {"CODE": "1742-6", "VALUE": "150", "UNITS": "[iU]/L"}, 150, "U/L"),
])
def test_each_test_ends_up_in_one_unit(load, row, value, unit):
    con = load(observations=[row])
    normalize(con)
    assert con.execute("SELECT value_number, unit FROM clean.observations").fetchall() == [
        (pytest.approx(value), unit)]


@pytest.mark.parametrize("change, reason, detail", [
    ({"UNITS": "mg/dL"}, "unexpected_unit", "UNITS"),
    ({"UNITS": ""}, "unexpected_unit", "UNITS"),
    ({"VALUE": "48"}, "implausible_value", "VALUE"),  # mmol/mol labelled as %
    ({"VALUE": "high", "TYPE": ""}, "non_numeric_value", "VALUE"),
    ({"CODE": "29303009", "TYPE": "text", "VALUE": "A" * 500}, "uncheckable_text_value", "VALUE"),
])
def test_unusable_result_is_rejected(load, change, reason, detail):
    con = load(observations=[OBSERVATION, OBSERVATION | change])
    normalize(con)
    assert rejection_summary(con) == [("observations", reason, detail, 1)]


def test_unlisted_test_uses_its_most_common_unit(load):
    new = OBSERVATION | {"CODE": "new-test", "UNITS": "mg"}
    con = load(observations=[new, new | {"VALUE": "7"}, new | {"UNITS": "kg"}])
    normalize(con)
    assert rejection_summary(con) == [("observations", "unexpected_unit", "UNITS", 1)]


@pytest.mark.parametrize("stop", ["2001-12-31T10:00:00Z", "2002-02-30T10:00:00Z", "soon"])
def test_impossible_stop_date_is_blanked_but_row_kept(load, stop):
    con = load(medications=[MEDICATION | {"STOP": stop}])
    normalize(con)
    assert con.execute("SELECT stop_date FROM clean.medications").fetchall() == [(None,)]
    assert changes(con)[("medications", "blanked_impossible_stop_date")] == 1


def test_dates_keep_the_day_as_written(load):
    con = load(observations=[OBSERVATION | {"DATE": "2003-01-02T01:00:00+05:30"}])
    normalize(con)
    assert str(con.execute("SELECT date FROM clean.observations").fetchone()[0]) == "2003-01-02"


def test_records_after_death_are_flagged_and_kept(load):
    con = load(patients=[PATIENT | {"DEATHDATE": "2002-06-01"}], conditions=[CONDITION])
    normalize(con)
    assert changes(con)[("observations", "flagged_after_death")] == 1
    assert con.execute("SELECT count(*) FROM clean.observations").fetchone() == (1,)


def test_clean_patients_have_no_direct_identifiers(load):
    con = load()
    normalize(con)
    columns = [row[0] for row in con.execute("DESCRIBE clean.patients").fetchall()]
    assert columns == ["source_row", "patient_id", "birth_date", "death_date",
                       "gender", "race", "ethnicity"]
