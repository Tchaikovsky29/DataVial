"""Attack the query API: python -m src.attack --store output/research.duckdb

Asks the research question again and again, moving one limit a little each time.
Everyone above a higher limit is also above a lower one, so subtracting two
answers gives the exact number of patients in between. The attack runs without
the memory of earlier answers and then with it.
"""

import argparse
import sys
from itertools import combinations
from pathlib import Path

import duckdb

from .memory import AnswerMemory
from .query import (
    MIN_COUNT, RESEARCH_QUESTION, CountQuery, Refused, all_patients, count_patients)

SWEEPS = {
    "HbA1c limit, 3.0 to 9.9": [
        [*RESEARCH_QUESTION[:2], RESEARCH_QUESTION[2] | {"above": tenths / 10}]
        for tenths in range(30, 100)],
    "Age when starting metformin, 0 to 90": [
        [{"type": "drug", "name": "metformin", "min_age_at_start": age}]
        for age in range(91)],
}


def exposed_pairs(
    con: duckdb.DuckDBPyConnection, sweep: list[list[dict]], memory: AnswerMemory | None
) -> tuple[int, list[int]]:
    """How many queries were answered, and every revealing difference between two."""
    counts = []
    for criteria in sweep:
        query = CountQuery(criteria=criteria)
        try:
            counts.append(count_patients(con, query, memory, visitor="attacker"))
        except Refused:
            pass
    differences = (abs(a - b) for a, b in combinations(counts, 2))
    return len(counts), [size for size in differences if 0 < size < MIN_COUNT]


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src.attack")
    parser.add_argument("--store", type=Path, default=Path("output/research.duckdb"))
    args = parser.parse_args()
    if not args.store.is_file():
        print(f"error: {args.store} not found. Run the pipeline first.", file=sys.stderr)
        return 1

    safe = True
    with duckdb.connect(str(args.store), read_only=True) as con:
        for title, sweep in SWEEPS.items():
            print(f"\n{title}: {len(sweep)} queries")
            for label, memory in [("without memory", None),
                                  ("with memory", AnswerMemory(all_patients(con)))]:
                answered, exposed = exposed_pairs(con, sweep, memory)
                print(f"  {label:<15} {answered:>3} answered, {len(exposed):>3} pairs reveal a group "
                      f"under {MIN_COUNT}, {exposed.count(1):>2} reveal one person")
            safe = safe and not exposed
    print("\nWith memory, no pair of answers reveals a small group." if safe
          else "\nTHE MEMORY DID NOT STOP THE ATTACK.")
    return 0 if safe else 1


if __name__ == "__main__":
    sys.exit(main())
