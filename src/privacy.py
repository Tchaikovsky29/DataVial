"""Stage 3: write the research store, which holds no identifying details.

The store is a new file built only from the ``clean.*`` tables. In it:

* each patient has one made-up ID, and nothing else that names them;
* all of a patient's dates move back by the same secret number of days;
* birth dates are replaced by the patient's age at each event;
* source row numbers and source order are gone, so rows cannot be matched up;
* text or demographic groups shared by fewer than ``MIN_GROUP`` patients are
  withheld.

Both the made-up IDs and the date shifts come from a secret key. The same key
gives the same results on every run; without it they cannot be worked out.
"""

import hashlib
import hmac
import os
import secrets
from pathlib import Path

import duckdb

MIN_GROUP = 10
MAX_SHIFT_DAYS = 365
OLDEST_AGE = 90  # Ages above this are stored as this.
WITHHELD = "withheld"
KEY_BYTES = 32


class PrivacyError(Exception):
    """The research store failed its safety check and was not published."""


def load_or_create_key(path: Path) -> bytes:
    """Read the secret key, creating it on the first run."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = path.read_bytes()
        if len(key) != KEY_BYTES:
            raise PrivacyError(f"{path} is not a valid key file")
        return key
    key = secrets.token_bytes(KEY_BYTES)
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(key)
    return key


def research_id(key: bytes, patient_id: str) -> str:
    return "P-" + _keyed_hash(key, "patient", patient_id).hex()[:20]


def shift_days(key: bytes, patient_id: str) -> int:
    """Days to move this patient's dates back: 1 to MAX_SHIFT_DAYS."""
    digest = _keyed_hash(key, "date-shift", patient_id)
    return int.from_bytes(digest[:8], "big") % MAX_SHIFT_DAYS + 1


def publish(con: duckdb.DuckDBPyConnection, key: bytes, target: Path) -> None:
    """Build the research store at ``target``, replacing it only if it is safe."""
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_suffix(".partial")
    draft.unlink(missing_ok=True)
    _build_patient_map(con, key)
    con.execute(f"ATTACH '{_escape(str(draft))}' AS research")
    try:
        _publish_patients(con)
        _publish_conditions(con)
        _publish_medications(con)
        _publish_observations(con)
        _publish_codebook(con)
        _check_no_identifiers(con)
    except BaseException:
        con.execute("DETACH research")
        draft.unlink(missing_ok=True)
        raise
    con.execute("DETACH research")
    draft.replace(target)


def _keyed_hash(key: bytes, purpose: str, value: str) -> bytes:
    return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).digest()


def _build_patient_map(con: duckdb.DuckDBPyConnection, key: bytes) -> None:
    """The only link between real and made-up IDs. It stays in the private store."""
    ids = [row[0] for row in con.execute("SELECT patient_id FROM clean.patients").fetchall()]
    new_ids = [research_id(key, patient_id) for patient_id in ids]
    if len(set(new_ids)) != len(ids):
        raise PrivacyError("Two patients were given the same made-up ID")
    con.execute(
        """
        CREATE OR REPLACE TABLE clean.patient_map AS
        SELECT unnest(?::VARCHAR[]) AS patient_id, unnest(?::VARCHAR[]) AS research_id,
               unnest(?::INTEGER[]) AS shift
        """,
        [ids, new_ids, [shift_days(key, patient_id) for patient_id in ids]],
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP VIEW people AS
        SELECT patient_id, research_id, shift, birth_date
        FROM clean.patients JOIN clean.patient_map USING (patient_id)
        """
    )


def _publish_patients(con: duckdb.DuckDBPyConnection) -> None:
    small = f"count(*) OVER (PARTITION BY gender, race, ethnicity) < {MIN_GROUP}"
    con.execute(
        f"""
        CREATE TABLE research.patients AS
        SELECT m.research_id AS patient_id, p.gender,
               CASE WHEN {small} THEN '{WITHHELD}' ELSE p.race END AS race,
               CASE WHEN {small} THEN '{WITHHELD}' ELSE p.ethnicity END AS ethnicity,
               p.death_date - m.shift AS death_date
        FROM clean.patients p JOIN clean.patient_map m USING (patient_id)
        ORDER BY 1
        """
    )


def _publish_conditions(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE TABLE research.conditions AS
        SELECT m.research_id AS patient_id,
               e.start_date - m.shift AS start_date, e.stop_date - m.shift AS stop_date,
               {_age_on('e.start_date')} AS age_at_start, e.code, e.after_death
        FROM clean.conditions e JOIN people m USING (patient_id)
        ORDER BY ALL
        """
    )


def _publish_medications(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE TABLE research.medications AS
        WITH common AS (
            SELECT list(ingredient) AS names FROM (
                SELECT ingredient FROM (
                    SELECT patient_id, unnest(ingredients) AS ingredient
                    FROM clean.medications)
                GROUP BY ingredient HAVING count(DISTINCT patient_id) >= {MIN_GROUP})
        )
        SELECT m.research_id AS patient_id,
               e.start_date - m.shift AS start_date, e.stop_date - m.shift AS stop_date,
               {_age_on('e.start_date')} AS age_at_start, e.code,
               [CASE WHEN list_contains(common.names, name) THEN name
                     ELSE '{WITHHELD}' END FOR name IN e.ingredients] AS ingredients,
               e.reason_code, e.after_death
        FROM clean.medications e JOIN people m USING (patient_id) CROSS JOIN common
        ORDER BY ALL
        """
    )


def _publish_observations(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(
        f"""
        CREATE TABLE research.observations AS
        WITH common_text AS (
            SELECT code, value_text FROM clean.observations
            WHERE value_text IS NOT NULL
            GROUP BY code, value_text HAVING count(DISTINCT patient_id) >= {MIN_GROUP}
        )
        SELECT m.research_id AS patient_id, e.date - m.shift AS date,
               {_age_on('e.date')} AS age_at_date, e.code, e.value_number,
               CASE WHEN e.value_text IS NOT NULL
                    THEN coalesce(t.value_text, '{WITHHELD}') END AS value_text,
               e.unit, e.after_death
        FROM clean.observations e JOIN people m USING (patient_id)
        LEFT JOIN common_text t ON t.code = e.code AND t.value_text = e.value_text
        ORDER BY ALL
        """
    )


def _publish_codebook(con: duckdb.DuckDBPyConnection) -> None:
    """What each code means. Codes used by few patients are left out."""
    con.execute(
        f"""
        CREATE TABLE research.codebook AS
        SELECT kind, code, description FROM (
            SELECT 'condition' AS kind, code, description, patient_id FROM clean.conditions
            UNION ALL
            SELECT 'reason', reason_code, reason, patient_id FROM clean.medications
            UNION ALL
            SELECT 'observation', code, description, patient_id FROM clean.observations)
        WHERE code IS NOT NULL AND description IS NOT NULL
        GROUP BY ALL HAVING count(DISTINCT patient_id) >= {MIN_GROUP}
        ORDER BY ALL
        """
    )


def _check_no_identifiers(con: duckdb.DuckDBPyConnection) -> None:
    """Search every distinct text in the store for any patient's identifiers.

    This is a second line of defence. It covers ID numbers, addresses and full
    names, but not single names, since a surname can also be an ordinary word.
    """
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE identifiers AS
        SELECT DISTINCT lower(trim(value)) AS value FROM (
            SELECT unnest([Id, SSN, DRIVERS, PASSPORT, ADDRESS,
                           "FIRST" || ' ' || "LAST"]) AS value
            FROM raw.patients)
        WHERE length(trim(value)) >= 5
        """
    )
    columns = con.execute(
        """
        SELECT table_name, column_name, data_type FROM duckdb_columns()
        WHERE database_name = 'research' AND data_type IN ('VARCHAR', 'VARCHAR[]')
        """
    ).fetchall()
    for table, column, data_type in columns:
        text = f"unnest({column})" if data_type == "VARCHAR[]" else column
        # Made-up IDs are one short token, so an exact match is enough for them.
        match = "t.value = i.value" if column == "patient_id" else "contains(t.value, i.value)"
        found = con.execute(
            f"""
            SELECT count(*) FROM (
                SELECT DISTINCT lower(value) AS value
                FROM (SELECT {text} AS value FROM research.{table})) t
            JOIN identifiers i ON {match}
            """
        ).fetchone()[0]
        if found:
            raise PrivacyError(f"Identifying details found in {table}.{column}")


def _age_on(date: str) -> str:
    """Whole years on the real date, so shifting cannot change anyone's age."""
    birth = "m.birth_date"
    had_birthday = f"(month({date}), day({date})) >= (month({birth}), day({birth}))"
    years = f"year({date}) - year({birth}) - CASE WHEN {had_birthday} THEN 0 ELSE 1 END"
    return f"least({years}, {OLDEST_AGE})"


def _escape(text: str) -> str:
    return text.replace("'", "''")
