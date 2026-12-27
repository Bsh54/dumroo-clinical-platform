#!/usr/bin/env python3
"""Short terminal demo: answer, privacy, differencing attack, date shifting.

Run after ``python run.py --data data --out out --shift-dates``:

    python demo/demo.py
"""

from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pipeline.privacy import differencing_risk, recover_by_differencing  # noqa: E402
from pipeline.query import QueryAPI  # noqa: E402

DB = os.path.join(ROOT, "out", "store.db")
SHIFTED = os.path.join(ROOT, "out", "store_shifted.db")


def line(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def main() -> int:
    api = QueryAPI(DB, min_cell=10)

    line("1. The research question")
    print("Patients 18+ at first metformin, type 2 diabetes,")
    print("with at least one HbA1c > 5.7 % on a later day.")
    print("ANSWER:", api.research_answer())

    line("2. Breakdown (no individual records)")
    print("By gender:", api.research_counts_by("gender"))
    print("By race:  ", api.research_counts_by("race"))
    print("By ethnicity:", api.research_counts_by("ethnicity"))

    line("2b. Sensitivity of the answer")
    print(api.sensitivity())

    line("2c. Quasi-identifier check")
    print(api.quasi_identifier_report())

    line("3. Small-cell suppression")
    print("age >= 50:", api.research_count(age_min=50))

    line("4. Why complementary suppression matters")
    base = api.research_answer()
    print("Published base count:", base)
    print("If we published nonhispanic = 60, an attacker subtracts:")
    print("  ", differencing_risk(base, 60, min_cell=10))
    print("With complementary suppression, both ethnicity cells are hidden:")
    print("  ", api.research_counts_by("ethnicity"))

    line("5. A simple subtraction attacker on a 2x2 table")
    matrix = [[None, 5], [10, 20]]
    row_totals = [15, 30]
    col_totals = [20, 25]
    print("Table with one hidden cell (None):", matrix)
    print("Row totals:", row_totals, "Column totals:", col_totals)
    print("Recovered:", recover_by_differencing(matrix, row_totals, col_totals, 45))

    line("6. Date shifting bonus")
    if os.path.exists(SHIFTED):
        api2 = QueryAPI(SHIFTED, min_cell=10)
        print("Original answer:", api.research_answer())
        print("Shifted answer: ", api2.research_answer())
        print("Preserved:", api.research_answer() == api2.research_answer())
        api2.close()
    else:
        print("Run run.py with --shift-dates first.")

    line("7. Query log")
    for row in api.query_log()[-8:]:
        print(" ", row["params"], "->", row["count"], "suppressed" if row["suppressed"] else "")

    api.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
