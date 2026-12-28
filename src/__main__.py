"""Command line: python -m src --data <folder>"""

import argparse
import sys
from pathlib import Path

from .ingest import IngestError
from .pipeline import print_report, run_pipeline
from .privacy import PrivacyError


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m src", description=__doc__)
    parser.add_argument("--data", type=Path, required=True,
                        help="folder holding the four source CSV files")
    parser.add_argument("--work", type=Path, default=Path("work"),
                        help="private folder for the store that still has identifiers")
    parser.add_argument("--output", type=Path, default=Path("output"),
                        help="folder for the research store, which has no identifiers")
    args = parser.parse_args()

    try:
        private_store, research_store = run_pipeline(args.data, args.work, args.output)
    except (IngestError, PrivacyError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    print_report(private_store)
    print(f"\nResearch store: {research_store}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
