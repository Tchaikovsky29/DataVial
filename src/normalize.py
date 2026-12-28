"""Stage 2: turn the accepted rows into ``clean.*`` tables.

Dates become DATE columns, drugs get generic names and each lab test has one
unit. Only fields that research queries need are carried forward: names,
addresses, ID numbers and encounter IDs stop here. Patient IDs are still the
original ones until the privacy stage replaces them.

``audit.changes`` counts the rows each rule altered. Rows removed here join
the others in ``audit.rejections``.
"""

import duckdb

from .drug_names import generic_ingredients, is_recognised
from .ingest import DATE_PATTERN, check_every_row_accounted_for
from .units import CONVERSIONS, LAB_TESTS_CSV, UNIT_SPELLINGS

# Longer text cannot be checked for identifying details. In the supplied data
# this is only ECG images stored as text; every other value is under 70 characters.
MAX_TEXT_LENGTH = 200


def normalize(con: duckdb.DuckDBPyConnection) -> None:
    """Build ``clean.*`` from ``staged.*``, replacing any earlier run."""
    con.execute("DROP SCHEMA IF EXISTS clean CASCADE")
    con.execute("CREATE SCHEMA clean")
    con.execute(
        "CREATE OR REPLACE TABLE audit.changes "
        "(table_name VARCHAR, rule VARCHAR, row_count BIGINT)"
    )
    _normalize_patients(con)
    _normalize_conditions(con)
    _normalize_medications(con)
    _normalize_observations(con)
    check_every_row_accounted_for(con, accepted_schema="clean")


def change_summary(con: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Altered rows as (table, rule, count)."""
    return con.execute("SELECT * FROM audit.changes ORDER BY ALL").fetchall()


def _normalize_patients(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE TABLE clean.patients AS
        WITH dated AS (
            SELECT *, {_start_date('BIRTHDATE')} AS birth,
                   {_optional_date('DEATHDATE')} AS death
            FROM staged.patients
        )
        SELECT source_row, Id AS patient_id, birth AS birth_date,
               CASE WHEN death BETWEEN birth AND current_date THEN death END AS death_date,
               GENDER AS gender, RACE AS race, ETHNICITY AS ethnicity
        FROM dated
        """
    )
    _count_change(con, "patients", "blanked_impossible_death_date",
                  "FROM clean.patients c JOIN staged.patients s USING (source_row) "
                  "WHERE c.death_date IS NULL AND trim(s.DEATHDATE) <> ''")


def _normalize_conditions(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE TABLE clean.conditions AS
        SELECT s.source_row, s.PATIENT AS patient_id,
               {_start_date('s.START')} AS start_date, {_stop_date('s')} AS stop_date,
               trim(s.CODE) AS code, s.DESCRIPTION AS description,
               {_after_death('s.START')} AS after_death
        FROM staged.conditions s JOIN clean.patients p ON p.patient_id = s.PATIENT
        """
    )
    _count_event_changes(con, "conditions")


def _normalize_medications(con: duckdb.DuckDBPyConnection) -> None:
    descriptions = [row[0] for row in con.execute(
        "SELECT DISTINCT DESCRIPTION FROM staged.medications").fetchall()]
    con.execute(
        "CREATE TABLE clean.drug_names "
        "(description VARCHAR, ingredients VARCHAR[], recognised BOOLEAN)"
    )
    for description in descriptions:
        ingredients = generic_ingredients(description)
        con.execute("INSERT INTO clean.drug_names VALUES (?, ?, ?)",
                    [description, ingredients, is_recognised(ingredients)])
    con.execute(
        f"""
        CREATE TABLE clean.medications AS
        SELECT s.source_row, s.PATIENT AS patient_id,
               {_start_date('s.START')} AS start_date, {_stop_date('s')} AS stop_date,
               trim(s.CODE) AS code, d.ingredients,
               s.REASONCODE AS reason_code, s.REASONDESCRIPTION AS reason,
               {_after_death('s.START')} AS after_death
        FROM staged.medications s
        JOIN clean.patients p ON p.patient_id = s.PATIENT
        JOIN clean.drug_names d ON d.description = s.DESCRIPTION
        """
    )
    _count_event_changes(con, "medications")
    _count_change(con, "medications", "replaced_with_generic_name",
                  "FROM staged.medications")
    _count_change(con, "medications", "flagged_unrecognised_drug_name",
                  "FROM staged.medications JOIN clean.drug_names "
                  "USING (description) WHERE NOT recognised")


def _normalize_observations(con: duckdb.DuckDBPyConnection) -> None:
    _load_unit_rules(con)
    # One row per observation, with its converted value and any reason to reject it.
    con.execute(
        f"""
        CREATE TEMP TABLE measured AS
        WITH typed AS (
            SELECT s.source_row, s.PATIENT, s.DATE, trim(s.CODE) AS code,
                   s.DESCRIPTION, s.VALUE, trim(s.UNITS) AS written_unit,
                   coalesce(u.standard, trim(s.UNITS)) AS spelled_unit,
                   s.TYPE = 'numeric' OR t.code IS NOT NULL AS is_numeric,
                   t.code IS NOT NULL AS is_listed,
                   t.unit AS listed_unit, t.lowest, t.highest
            FROM staged.observations s
            LEFT JOIN lab_tests t ON t.code = trim(s.CODE)
            LEFT JOIN unit_spellings u ON u.written = trim(s.UNITS)
        ),
        -- A test we have no entry for uses the unit most of its rows have.
        usual AS (
            SELECT code, spelled_unit AS usual_unit
            FROM typed WHERE is_numeric AND NOT is_listed
            GROUP BY code, spelled_unit
            QUALIFY row_number() OVER (
                PARTITION BY code ORDER BY count(*) DESC, spelled_unit) = 1
        ),
        valued AS (
            SELECT typed.*,
                   CASE WHEN is_numeric THEN try_cast(VALUE AS DOUBLE) END AS number,
                   CASE WHEN is_listed THEN listed_unit ELSE usual_unit END AS unit
            FROM typed LEFT JOIN usual USING (code)
        ),
        converted AS (
            SELECT v.*, c.rule,
                   CASE WHEN c.rule = 'converted_unit'
                        THEN round(number * c.factor + c.offset_by, 4)
                        ELSE number END AS value_number
            FROM valued v LEFT JOIN unit_conversions c
              ON c.code = v.code AND c.from_unit = v.spelled_unit
             AND v.number >= c.low AND v.number < c.high
        )
        SELECT *, CASE
            WHEN NOT is_numeric AND length(VALUE) > {MAX_TEXT_LENGTH}
                THEN 'uncheckable_text_value'
            WHEN is_numeric AND NOT coalesce(isfinite(number), false)
                THEN 'non_numeric_value'
            WHEN is_numeric AND rule IS NULL AND spelled_unit IS DISTINCT FROM unit
                THEN 'unexpected_unit'
            WHEN value_number < lowest OR value_number > highest
                THEN 'implausible_value'
        END AS reason
        FROM converted
        """
    )
    con.execute(
        """
        INSERT INTO audit.rejections
        SELECT 'observations', 'record', source_row, reason,
               CASE WHEN reason = 'unexpected_unit' THEN 'UNITS' ELSE 'VALUE' END
        FROM measured WHERE reason IS NOT NULL
        """
    )
    con.execute(
        f"""
        CREATE TABLE clean.observations AS
        SELECT m.source_row, m.PATIENT AS patient_id, {_start_date('m.DATE')} AS date,
               m.code, m.DESCRIPTION AS description, m.value_number,
               CASE WHEN NOT is_numeric THEN m.VALUE END AS value_text,
               CASE WHEN is_numeric THEN m.unit END AS unit,
               {_after_death('m.DATE')} AS after_death
        FROM measured m JOIN clean.patients p ON p.patient_id = m.PATIENT
        WHERE m.reason IS NULL
        """
    )
    kept = "FROM measured WHERE reason IS NULL AND is_numeric"
    _count_change(con, "observations", "standardised_unit_spelling",
                  f"{kept} AND spelled_unit <> written_unit")
    for rule in sorted({conversion.rule for conversion in CONVERSIONS}):
        _count_change(con, "observations", rule, f"{kept} AND rule = '{rule}'")
    _count_change(con, "observations", "flagged_after_death",
                  "FROM clean.observations WHERE after_death")
    con.execute("DROP TABLE measured")


def _load_unit_rules(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE lab_tests AS
        SELECT code, unit, lowest, highest FROM read_csv(?, header = true, columns = {
            'code': 'VARCHAR', 'unit': 'VARCHAR', 'lowest': 'DOUBLE',
            'highest': 'DOUBLE', 'test': 'VARCHAR'})
        """,
        [str(LAB_TESTS_CSV)],
    )
    con.execute("CREATE OR REPLACE TEMP TABLE unit_spellings (written VARCHAR, standard VARCHAR)")
    con.executemany("INSERT INTO unit_spellings VALUES (?, ?)", list(UNIT_SPELLINGS.items()))
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE unit_conversions (
            code VARCHAR, from_unit VARCHAR, low DOUBLE, high DOUBLE,
            factor DOUBLE, offset_by DOUBLE, rule VARCHAR)
        """
    )
    con.executemany("INSERT INTO unit_conversions VALUES (?, ?, ?, ?, ?, ?, ?)", CONVERSIONS)


def _count_event_changes(con: duckdb.DuckDBPyConnection, table: str) -> None:
    _count_change(con, table, "blanked_impossible_stop_date",
                  f"FROM clean.{table} c JOIN staged.{table} s USING (source_row) "
                  "WHERE c.stop_date IS NULL AND trim(s.STOP) <> ''")
    _count_change(con, table, "flagged_after_death",
                  f"FROM clean.{table} WHERE after_death")


def _count_change(
    con: duckdb.DuckDBPyConnection, table: str, rule: str, from_where: str
) -> None:
    con.execute(f"INSERT INTO audit.changes SELECT ?, ?, count(*) {from_where}",
                [table, rule])


def _start_date(column: str) -> str:
    """Ingestion already proved this date valid; keep the day as written."""
    return f"CAST(left({column}, 10) AS DATE)"


def _optional_date(column: str) -> str:
    """NULL when blank or invalid."""
    return (f"CASE WHEN regexp_full_match({column}, '{DATE_PATTERN}') "
            f"THEN try_cast(left({column}, 10) AS DATE) END")


def _stop_date(alias: str) -> str:
    stop = _optional_date(f"{alias}.STOP")
    return f"CASE WHEN {stop} >= {_start_date(f'{alias}.START')} THEN {stop} END"


def _after_death(column: str) -> str:
    return f"coalesce({_start_date(column)} > p.death_date, false)"
