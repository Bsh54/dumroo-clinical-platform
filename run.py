#!/usr/bin/env python3
"""One command to run the whole pipeline on any folder with the same layout.

    python run.py --data data/ --out out/

Optional:
    --shift-dates     also build a per-patient date-shifted store and compare
    --min-cell 10     suppression threshold for the query API
    --salt HEX        pseudonymisation salt (otherwise read/generated in out/)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
import time

from pipeline.ingest import ingest
from pipeline.query import QueryAPI
from pipeline.report import write_report


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Mini clinical data platform")
    parser.add_argument("--data", default="data", help="folder with the four CSV files")
    parser.add_argument("--out", default="out", help="output folder")
    parser.add_argument("--shift-dates", action="store_true", help="build a date-shifted store too")
    parser.add_argument("--min-cell", type=int, default=10, help="small-cell threshold")
    parser.add_argument("--salt", default=None, help="pseudonymisation salt")
    args = parser.parse_args()

    os.makedirs(args.out, exist_ok=True)
    salt = args.salt
    if not salt:
        salt_path = os.path.join(args.out, "salt.txt")
        if os.path.exists(salt_path):
            salt = open(salt_path, encoding="utf-8").read().strip()
        else:
            salt = secrets.token_hex(16)
            with open(salt_path, "w", encoding="utf-8") as fh:
                fh.write(salt + "\n")
    print(f"Data: {os.path.abspath(args.data)}")
    print(f"Out:  {os.path.abspath(args.out)}")
    print(f"Salt: {salt[:8]}... (stored in {os.path.join(args.out, 'salt.txt')})")

    t0 = time.time()
    db_path = os.path.join(args.out, "store.db")
    input_hashes = {}
    for name in ("patients.csv", "conditions.csv", "medications.csv", "observations.csv"):
        path = os.path.join(args.data, name)
        if os.path.exists(path):
            input_hashes[name] = sha256_file(path)
    print("\n[1/3] Ingesting and normalising...")
    stats = ingest(args.data, db_path, salt=salt, shift_dates=False)
    print(f"      done in {time.time() - t0:.1f}s")
    for name, s in stats["files"].items():
        print(f"      {name}: {s['rows']} rows, {s['kept']} kept, {s['rejected']} rejected")

    print("\n[2/3] Answering the research question...")
    api = QueryAPI(db_path, min_cell=args.min_cell)
    answer = api.research_answer()
    sensitivity = api.sensitivity()
    quasi = api.quasi_identifier_report()
    print(f"      ANSWER = {answer} patients")
    print(f"      sensitivity: same-day included = {sensitivity.get('same_day_included')}, "
          f"A1c >= 5.7 = {sensitivity.get('a1c_at_least_5_7')}")
    print(f"      quasi-identifiers: {quasi.get('classes')} classes, "
          f"smallest = {quasi.get('min_class_size')}, "
          f"below k={quasi.get('k')}: {quasi.get('classes_below_k')}")
    api.close()

    shifted_answer = None
    if args.shift_dates:
        print("\n[3/3] Building the date-shifted store and checking the answer...")
        shifted_db = os.path.join(args.out, "store_shifted.db")
        ingest(args.data, shifted_db, salt=salt, shift_dates=True)
        api2 = QueryAPI(shifted_db, min_cell=args.min_cell)
        shifted_answer = api2.research_answer()
        api2.close()
        print(f"      shifted ANSWER = {shifted_answer} patients")
        print(f"      preserved: {shifted_answer == answer}")
    else:
        print("\n[3/3] Date shifting skipped (use --shift-dates to test it).")

    report_path = write_report(
        args.out,
        stats,
        answer,
        shifted_answer,
        input_hashes=input_hashes,
        sensitivity=sensitivity,
        quasi_identifiers=quasi,
    )
    print(f"\nReport: {report_path}")
    print(f"Store:  {os.path.abspath(db_path)}")
    print(f"Total time: {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
