#!/usr/bin/env python3
"""Break the pipeline with bad inputs and show how it responds.

Creates a copy of the data folder, appends five bad rows, runs the pipeline
and prints the rejection reasons plus the converted HbA1c value.

    python tests/make_bad_inputs.py
"""

from __future__ import annotations

import csv
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pipeline.ingest import ingest  # noqa: E402
from pipeline.query import QueryAPI  # noqa: E402

DATA = os.path.join(ROOT, "data")
WORK = os.path.join(ROOT, "tests", "bad_inputs_data")
OUT = os.path.join(ROOT, "tests", "bad_inputs_out")


def main() -> int:
    if os.path.exists(WORK):
        shutil.rmtree(WORK)
    os.makedirs(WORK)
    for name in ("patients.csv", "conditions.csv", "medications.csv", "observations.csv"):
        shutil.copy(os.path.join(DATA, name), os.path.join(WORK, name))

    with open(os.path.join(DATA, "patients.csv"), newline="", encoding="utf-8") as fh:
        patients = list(csv.DictReader(fh))
    patient_id = patients[0]["Id"]
    with open(os.path.join(DATA, "observations.csv"), newline="", encoding="utf-8") as fh:
        first_obs = next(csv.DictReader(fh))
    encounter = first_obs.get("ENCOUNTER", "")
    first_obs_line = ",".join(first_obs.values())

    # 1. Wrong unit: HbA1c in mmol/mol (58 mmol/mol = 7.46 %).
    with open(os.path.join(WORK, "observations.csv"), "a", encoding="utf-8") as fh:
        fh.write(
            f"2026-01-02T00:00:00Z,{patient_id},{encounter},4548-4,"
            f"Hemoglobin A1c/Hemoglobin.total in Blood,58,mmol/mol,numeric\n"
        )
        # 2. Negative value.
        fh.write(
            f"2026-01-03T00:00:00Z,{patient_id},{encounter},4548-4,"
            f"Hemoglobin A1c/Hemoglobin.total in Blood,-1,%,numeric\n"
        )
        # 3. Exact duplicate of an existing row.
        fh.write(first_obs_line + "\n")

    # 4. Impossible date.
    with open(os.path.join(WORK, "conditions.csv"), "a", encoding="utf-8") as fh:
        fh.write(f"2026-02-30,,{patient_id},{encounter},44054006,Diabetes\n")

    # 5. Unknown patient.
    with open(os.path.join(WORK, "medications.csv"), "a", encoding="utf-8") as fh:
        fh.write(
            "2020-01-01T00:00:00Z,,00000000-0000-0000-0000-000000000000,,"
            "000000,999999,Metformin hydrochloride 500 MG Oral Tablet,1,0,1,1,,\n"
        )

    print("Running pipeline on the broken copy...")
    stats = ingest(WORK, os.path.join(OUT, "store.db"), salt="bad-inputs-demo", shift_dates=False)
    print("\nRejections by reason:")
    for file, reasons in stats["reject_reasons"].items():
        for reason, n in sorted(reasons.items()):
            print(f"  {file}: {reason} = {n}")

    api = QueryAPI(os.path.join(OUT, "store.db"), min_cell=10)
    print("\nResearch answer on the broken copy:", api.research_answer())
    print("Converted HbA1c row (58 mmol/mol -> %):")
    row = api.conn.execute(
        "SELECT value, unit FROM observations WHERE code='4548-4' AND date='2026-01-02'"
    ).fetchone()
    print("  ", dict(row) if row else None)
    print("\nQuery that singles out a small group (age >= 50):")
    print("  ", api.research_count(age_min=50))
    api.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
