"""Query API: python -m src.api --store output/research.duckdb

It reads only the research store and returns only counts, never records. The web
pages are a front end for the same endpoints and have no access of their own.
"""

import argparse
import sys
from pathlib import Path
from typing import Literal
from uuid import uuid4

import duckdb
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .memory import AnswerMemory
from .privacy import WITHHELD
from .query import (
    RESEARCH_QUESTION, CountQuery, Refused, all_patients, count_everyone, count_patients,
    find_patients)

# The built web pages. Its source is in frontend/.
WEB_PAGE = Path(__file__).parent / "web"


class CountResult(BaseModel):
    patients: int


class CodeEntry(BaseModel):
    code: str
    description: str
    unit: str | None = None  # only lab tests with numeric results have one


def create_app(store: Path, separate_visitors: bool = False) -> FastAPI:
    """Serve one research store.

    Everyone shares one memory of earlier answers, unless ``separate_visitors``
    gives each browser its own, so that strangers cannot block each other.
    """
    # Read-only, and with no access to any other file on the machine.
    con = duckdb.connect(
        str(store), read_only=True, config={"enable_external_access": "false"})
    # Normalization gives each lab test one unit, so any row will do.
    units = dict(con.execute(
        "SELECT code, any_value(unit) FROM observations "
        "WHERE value_number IS NOT NULL GROUP BY code").fetchall())
    memory = _memory_with_research_question(con)
    app = FastAPI(
        title="DataVial",
        description="Counts of patients by diagnosis, drug and lab value. "
                    "Counts that would describe fewer than 10 patients are refused.",
    )

    @app.middleware("http")
    async def identify_visitor(request: Request, call_next):
        request.state.visitor = "everyone"
        if not separate_visitors:
            return await call_next(request)
        known = request.cookies.get("visitor", "")
        visitor = known if len(known) == 32 else uuid4().hex
        request.state.visitor = visitor
        response = await call_next(request)
        if visitor != known:
            response.set_cookie("visitor", visitor, httponly=True, samesite="lax")
        return response

    @app.post("/count", responses={403: {"description": "Too few patients"}})
    def count(query: CountQuery, request: Request) -> CountResult:
        """How many patients meet every criterion."""
        try:
            return CountResult(patients=count_patients(
                con.cursor(), query, memory, request.state.visitor))
        except Refused as refusal:
            raise HTTPException(status_code=403, detail=str(refusal)) from None

    @app.get("/total", responses={403: {"description": "Too few patients"}})
    def total() -> CountResult:
        """How many patients the store holds, before any criteria."""
        try:
            return CountResult(patients=count_everyone(con.cursor()))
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
        known_units = units if kind == "observation" else {}
        return [CodeEntry(code=code, description=text, unit=known_units.get(code))
                for code, text in rows]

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

    if WEB_PAGE.is_dir():
        app.mount("/", StaticFiles(directory=WEB_PAGE, html=True))
    return app


def _memory_with_research_question(con: duckdb.DuckDBPyConnection) -> AnswerMemory:
    """Treat the research question and its steps as already answered.

    They can then always be asked, whatever a visitor asked first.
    """
    memory = AnswerMemory(all_patients(con))
    for steps in range(1, len(RESEARCH_QUESTION) + 1):
        try:
            memory.publish(find_patients(con, CountQuery(criteria=RESEARCH_QUESTION[:steps])))
        except Refused:
            pass  # Too few patients in this store, so it is not answered anyway.
    return memory


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src.api")
    parser.add_argument("--store", type=Path, default=Path("output/research.duckdb"))
    parser.add_argument("--host", default="127.0.0.1",
                        help="address to listen on; the default is this machine only")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--separate-visitors", action="store_true",
                        help="remember answers per browser, for a public site")
    args = parser.parse_args()
    if not args.store.is_file():
        print(f"error: {args.store} not found. Run the pipeline first.", file=sys.stderr)
        return 1

    import uvicorn

    uvicorn.run(create_app(args.store, args.separate_visitors), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
