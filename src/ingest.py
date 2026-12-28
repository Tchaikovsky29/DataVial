"""Stage 1: load the four CSV files and log every row that is rejected.

Each file becomes ``raw.<table>`` (text exactly as written, plus a
``source_row`` number) and ``staged.<table>`` (the rows that passed). Every
other row has exactly one entry in ``audit.rejections``.

The raw and staged schemas still contain identifiers. They belong in the
private work store and must never be published. The rejection log holds only
file, row number and reason, never cell values.
"""

import csv
from pathlib import Path

import duckdb

from .schema import ALL_TABLES, EVENT_TABLES, OBSERVATIONS, PATIENTS, Table


class IngestError(Exception):
    """The folder cannot be loaded at all, e.g. a file or column is missing."""


# A date, optionally followed by a time and a UTC offset.
DATE_PATTERN = (
    r"\d{4}-\d{2}-\d{2}"
    r"(T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})?)?"
)


def ingest(con: duckdb.DuckDBPyConnection, data_dir: Path) -> None:
    """Load ``data_dir`` into ``con``, replacing any earlier run."""
    headers = {table.name: _read_header(data_dir, table) for table in ALL_TABLES}

    for schema in ("raw", "staged", "audit"):
        con.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        con.execute(f"CREATE SCHEMA {schema}")
    con.execute(
        """
        CREATE TABLE audit.rejections (
            table_name VARCHAR NOT NULL,
            row_kind VARCHAR NOT NULL,   -- 'record' or 'line', see README
            row_number BIGINT NOT NULL,
            reason VARCHAR NOT NULL,
            detail VARCHAR               -- column involved, never its value
        )
        """
    )

    for table in ALL_TABLES:
        _load_raw(con, data_dir, table, headers[table.name])

    # Patients first: the other tables are checked against accepted patients.
    _reject_invalid_rows(con, PATIENTS)
    _reject_conflicting_patients(con)
    _reject_duplicates_and_stage(con, PATIENTS)
    for table in EVENT_TABLES:
        _reject_invalid_rows(con, table)
        _reject_unlinked_events(con, table)
        _reject_duplicates_and_stage(con, table)

    check_every_row_accounted_for(con, accepted_schema="staged")


def rejection_summary(con: duckdb.DuckDBPyConnection) -> list[tuple]:
    """Rejected rows as (table, reason, detail, count)."""
    return con.execute(
        """
        SELECT table_name, reason, detail, count(*)
        FROM audit.rejections GROUP BY ALL ORDER BY ALL
        """
    ).fetchall()


def row_counts(
    con: duckdb.DuckDBPyConnection, accepted_schema: str = "staged"
) -> list[tuple]:
    """Row totals as (table, read, rejected, accepted)."""
    counts = []
    for table in ALL_TABLES:
        loaded = _scalar(con, f"SELECT count(*) FROM raw.{table.name}")
        accepted = _scalar(con, f"SELECT count(*) FROM {accepted_schema}.{table.name}")
        malformed, rejected = con.execute(
            """
            SELECT count(*) FILTER (row_kind = 'line'), count(*)
            FROM audit.rejections WHERE table_name = ?
            """,
            [table.name],
        ).fetchone()
        counts.append((table.name, loaded + malformed, rejected, accepted))
    return counts


def check_every_row_accounted_for(
    con: duckdb.DuckDBPyConnection, accepted_schema: str
) -> None:
    """Fail if any row was neither accepted nor logged as rejected."""
    for name, read, rejected, accepted in row_counts(con, accepted_schema):
        if read != rejected + accepted:
            raise RuntimeError(
                f"{name}: read {read} rows but {accepted} accepted + {rejected} rejected"
            )


def _read_header(data_dir: Path, table: Table) -> list[str]:
    path = data_dir / table.filename
    if not path.is_file():
        raise IngestError(f"Missing file: {path}")
    with path.open(encoding="utf-8-sig", newline="") as handle:
        header = next(csv.reader(handle), [])
    missing = [column for column in table.columns if column not in header]
    if missing:
        raise IngestError(f"{table.filename} is missing columns: {', '.join(missing)}")
    if len(set(header)) != len(header):
        raise IngestError(f"{table.filename} has repeated column names")
    return header


def _load_raw(
    con: duckdb.DuckDBPyConnection, data_dir: Path, table: Table, header: list[str]
) -> None:
    """Load every column as text, so no value is silently changed on the way in.

    Lines that are not valid CSV for this header go to the rejection log.
    """
    con.execute("DROP TABLE IF EXISTS reject_errors")
    con.execute("DROP TABLE IF EXISTS reject_scans")
    try:
        con.execute(
            f"""
            CREATE TABLE raw.{table.name} AS
            SELECT row_number() OVER () AS source_row, {_column_list(table)}
            FROM read_csv(
                ?, columns = ?, header = true, auto_detect = false,
                delim = ',', quote = '"', escape = '"', store_rejects = true
            )
            """,
            [str(data_dir / table.filename), {column: "VARCHAR" for column in header}],
        )
    except duckdb.InvalidInputException:
        # DuckDB's own message can quote a source line, so it is not passed on.
        raise IngestError(
            f"{table.filename} cannot be read as CSV. "
            "Check for mixed line endings or an unclosed quote."
        ) from None
    con.execute(
        """
        INSERT INTO audit.rejections
        SELECT ?, 'line', line, 'malformed_line', min(error_type::VARCHAR)
        FROM reject_errors GROUP BY line
        """,
        [table.name],
    )


def _reject_invalid_rows(con: duckdb.DuckDBPyConnection, table: Table) -> None:
    """Checks that need only the row itself, most basic problem first."""
    for column in table.required:
        _reject(con, table, "missing_required_value", column,
                f"coalesce(trim(r.{column}), '') = ''")

    date = f"r.{table.date_column}"
    _reject(con, table, "invalid_date", table.date_column, f"NOT {_is_valid_date(date)}")
    _reject(con, table, "date_in_future", table.date_column,
            f"{_calendar_date(date)} > current_date")

    if table is OBSERVATIONS:
        _reject(con, table, "non_numeric_value", "VALUE",
                "r.TYPE = 'numeric' AND NOT "
                "coalesce(isfinite(try_cast(r.VALUE AS DOUBLE)), false)")


def _reject_conflicting_patients(con: duckdb.DuckDBPyConnection) -> None:
    """One Id with different details: we cannot tell which is right, so drop all."""
    columns = _column_list(PATIENTS)
    _reject(con, PATIENTS, "conflicting_patient_id", "Id",
            f"""r.Id IN (
                SELECT Id FROM (SELECT DISTINCT {columns} FROM raw.patients
                                WHERE source_row NOT IN ({_rejected_rows(PATIENTS)}))
                GROUP BY Id HAVING count(*) > 1)""")


def _reject_unlinked_events(con: duckdb.DuckDBPyConnection, table: Table) -> None:
    _reject(con, table, "unknown_patient", "PATIENT",
            "NOT EXISTS (SELECT 1 FROM raw.patients p WHERE p.Id = r.PATIENT)")
    _reject(con, table, "patient_was_rejected", "PATIENT",
            "NOT EXISTS (SELECT 1 FROM staged.patients p WHERE p.Id = r.PATIENT)")
    _reject(con, table, "before_birth", table.date_column,
            f"""EXISTS (SELECT 1 FROM staged.patients p WHERE p.Id = r.PATIENT
                AND {_calendar_date(f'r.{table.date_column}')}
                    < {_calendar_date('p.BIRTHDATE')})""")


def _reject_duplicates_and_stage(con: duckdb.DuckDBPyConnection, table: Table) -> None:
    """Keep the first of any rows that match in every column, then stage the rest."""
    _reject(con, table, "exact_duplicate", None,
            f"""r.source_row NOT IN (
                SELECT min(source_row) FROM raw.{table.name}
                WHERE source_row NOT IN ({_rejected_rows(table)})
                GROUP BY {_column_list(table)})""")
    con.execute(
        f"""
        CREATE TABLE staged.{table.name} AS
        SELECT * FROM raw.{table.name}
        WHERE source_row NOT IN ({_rejected_rows(table)})
        """
    )


def _reject(
    con: duckdb.DuckDBPyConnection,
    table: Table,
    reason: str,
    detail: str | None,
    condition: str,
) -> None:
    """Log rows matching ``condition`` unless an earlier check already did."""
    con.execute(
        f"""
        INSERT INTO audit.rejections
        SELECT ?, 'record', r.source_row, ?, ?
        FROM raw.{table.name} r
        WHERE r.source_row NOT IN ({_rejected_rows(table)}) AND ({condition})
        """,
        [table.name, reason, detail],
    )


def _rejected_rows(table: Table) -> str:
    return (
        "SELECT row_number FROM audit.rejections "
        f"WHERE table_name = '{table.name}' AND row_kind = 'record'"
    )


def _calendar_date(expression: str) -> str:
    """The date as written in the file, with no time zone conversion."""
    return f"try_cast(left({expression}, 10) AS DATE)"


def _is_valid_date(expression: str) -> str:
    return (
        f"(regexp_full_match({expression}, '{DATE_PATTERN}')"
        f" AND {_calendar_date(expression)} IS NOT NULL"
        f" AND (length({expression}) = 10"
        f" OR try_cast(substr({expression}, 12, 8) AS TIME) IS NOT NULL))"
    )


def _column_list(table: Table) -> str:
    return ", ".join(f'"{column}"' for column in table.columns)


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    return con.execute(sql).fetchone()[0]
