"""Command line: python -m src --data <folder>"""

import argparse
import sys
from pathlib import Path

import duckdb

from .ingest import IngestError, ingest, rejection_summary, row_counts
from .normalize import change_summary, normalize


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src", description=__doc__)
    parser.add_argument("--data", type=Path, required=True,
                        help="folder holding the four source CSV files")
    parser.add_argument("--work", type=Path, default=Path("work"),
                        help="private folder for the store that still has identifiers")
    args = parser.parse_args()

    args.work.mkdir(parents=True, exist_ok=True)
    store = args.work / "private.duckdb"
    store.unlink(missing_ok=True)  # every run is a full rebuild
    with duckdb.connect(store) as con:
        try:
            ingest(con, args.data)
        except IngestError as error:
            print(f"error: {error}", file=sys.stderr)
            return 1
        normalize(con)
        _print_report(con)
    return 0


def _print_report(con: duckdb.DuckDBPyConnection) -> None:
    print(f"{'table':<14}{'read':>12}{'rejected':>12}{'accepted':>12}")
    for name, read, rejected, accepted in row_counts(con, "clean"):
        print(f"{name:<14}{read:>12,}{rejected:>12,}{accepted:>12,}")
    print("\nRejected rows by reason")
    for name, reason, detail, count in rejection_summary(con):
        print(f"  {name}: {reason}{f' ({detail})' if detail else ''}: {count:,}")
    print("\nChanged rows by rule")
    for name, rule, count in change_summary(con):
        print(f"  {name}: {rule}: {count:,}")


if __name__ == "__main__":
    sys.exit(main())
