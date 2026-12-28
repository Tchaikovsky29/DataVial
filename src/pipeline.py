"""Run every stage: source folder in, research store out."""

from pathlib import Path

import duckdb

from .ingest import ingest, rejection_summary, row_counts
from .normalize import change_summary, normalize
from .privacy import load_or_create_key, publish


def run_pipeline(data: Path, work: Path, output: Path) -> tuple[Path, Path]:
    """Rebuild both stores and return their paths as (private, research)."""
    work.mkdir(parents=True, exist_ok=True)
    work.chmod(0o700)  # it holds identifiers and the secret key
    private_store = work / "private.duckdb"
    research_store = output / "research.duckdb"
    private_store.unlink(missing_ok=True)  # every run is a full rebuild
    with duckdb.connect(str(private_store)) as con:
        ingest(con, data)
        normalize(con)
        publish(con, load_or_create_key(work / "secret.key"), research_store)
    return private_store, research_store


def print_report(private_store: Path) -> None:
    """Show how many rows each rule rejected or changed."""
    with duckdb.connect(str(private_store), read_only=True) as con:
        print(f"{'table':<14}{'read':>12}{'rejected':>12}{'accepted':>12}")
        for name, read, rejected, accepted in row_counts(con, "clean"):
            print(f"{name:<14}{read:>12,}{rejected:>12,}{accepted:>12,}")
        print("\nRejected rows by reason")
        for name, reason, detail, count in rejection_summary(con):
            print(f"  {name}: {reason}{f' ({detail})' if detail else ''}: {count:,}")
        print("\nChanged rows by rule")
        for name, rule, count in change_summary(con):
            print(f"  {name}: {rule}: {count:,}")
