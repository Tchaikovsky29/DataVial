"""Unit rules for lab tests.

``reference/lab_tests.csv`` lists the one unit used for each test, and for
some tests the range of values that is physically believable. A value in any
other unit is used only if a rule below says how; otherwise it is rejected.
"""

from pathlib import Path
from typing import NamedTuple

LAB_TESTS_CSV = Path(__file__).parent / "reference" / "lab_tests.csv"

# Different spellings of the same unit, whatever the test.
UNIT_SPELLINGS = {
    "[iU]/L": "U/L",
    "IU/L": "U/L",
    "K/uL": "10*3/uL",
    "ng/dl": "ng/dL",
    "mg/dl": "mg/dL",
    "g/dl": "g/dL",
    "{#}": "{count}",
}


class Conversion(NamedTuple):
    """new value = value * factor + offset, for source values in [low, high)."""

    code: str
    from_unit: str
    low: float
    high: float
    factor: float
    offset: float
    rule: str


INFINITY = float("inf")

CONVERSIONS = [
    # HbA1c: IFCC to NGSP master equation.
    Conversion("4548-4", "mmol/mol", 0, INFINITY, 0.09148, 2.152, "converted_unit"),
    # Glucose: molar mass 180.16 g/mol.
    Conversion("2339-0", "mmol/L", 0, INFINITY, 18.016, 0, "converted_unit"),
    Conversion("2345-7", "mmol/L", 0, INFINITY, 18.016, 0, "converted_unit"),
    # Globulin is normally 2-4 g/dL (20-40 g/L), so "2.7 g/L" is a wrong label.
    Conversion("10834-0", "g/L", 0, 10, 1, 0, "corrected_unit_label"),
    Conversion("10834-0", "g/L", 10, INFINITY, 0.1, 0, "converted_unit"),
    # This LOINC code is defined per 1.73 m2; the shorter label leaves that out.
    Conversion("33914-3", "mL/min", 0, INFINITY, 1, 0, "corrected_unit_label"),
]
