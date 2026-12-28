"""Query API: python -m src.api --store output/research.duckdb

It reads only the research store and returns only counts, never records.
"""

import argparse
import sys
from pathlib import Path
from typing import Literal

import duckdb
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from .privacy import WITHHELD
from .query import CountQuery, Refused, count_patients


class CountResult(BaseModel):
    patients: int


class CodeEntry(BaseModel):
    code: str
    description: str


def create_app(store: Path) -> FastAPI:
    # Read-only, and with no access to any other file on the machine.
    con = duckdb.connect(
        str(store), read_only=True, config={"enable_external_access": "false"})
    app = FastAPI(
        title="DataVial",
        description="Counts of patients by diagnosis, drug and lab value. "
                    "Counts that would describe fewer than 10 patients are refused.",
    )

    @app.post("/count", responses={403: {"description": "Too few patients"}})
    def count(query: CountQuery) -> CountResult:
        """How many patients meet every criterion."""
        try:
            return CountResult(patients=count_patients(con.cursor(), query))
        except Refused as refusal:
            raise HTTPException(status_code=403, detail=str(refusal)) from None

    @app.get("/codes/{kind}")
    def codes(
        kind: Literal["condition", "observation"],
        search: str = Query("", max_length=100),
    ) -> list[CodeEntry]:
        """Look up codes by description. Codes used by few patients are not listed."""
        rows = con.cursor().execute(
            """
            SELECT code, description FROM codebook
            WHERE kind = ? AND contains(lower(description), lower(?))
            ORDER BY description, code
            """,
            [kind, search],
        ).fetchall()
        return [CodeEntry(code=code, description=text) for code, text in rows]

    @app.get("/drugs")
    def drugs() -> list[str]:
        """Generic drug names that can be queried."""
        rows = con.cursor().execute(
            """
            SELECT DISTINCT name FROM (SELECT unnest(ingredients) AS name FROM medications)
            WHERE name <> ? ORDER BY name
            """,
            [WITHHELD],
        ).fetchall()
        return [name for name, in rows]

    return app


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src.api")
    parser.add_argument("--store", type=Path, default=Path("output/research.duckdb"))
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not args.store.is_file():
        print(f"error: {args.store} not found. Run the pipeline first.", file=sys.stderr)
        return 1

    import uvicorn

    # Local only: there are no user accounts yet.
    uvicorn.run(create_app(args.store), host="127.0.0.1", port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
