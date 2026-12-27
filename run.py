#!/usr/bin/env python3
"""Run the clinical data pipeline on any folder with the four CSV files."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import sys
import time

from pipeline.config import A1C_CODE, METFORMIN, T2D_CODE, CohortSpec
from pipeline.ingest import ingest
from pipeline.query import QueryAPI
from pipeline.report import write_report


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Mini clinical data platform")
    parser.add_argument("--data", default="data", help="folder with the four CSV files")
    parser.add_argument("--out", default="out", help="output folder")
    parser.add_argument("--shift-dates", action="store_true", help="build a date-shifted store too")
    parser.add_argument("--min-cell", type=int, default=10, help="small-cell threshold")
    parser.add_argument("--salt", default=None, help="pseudonymisation salt")
    parser.add_argument("--spec", default=None, help="JSON file with a cohort specification")
    parser.add_argument("--drug", default=METFORMIN, help="generic drug name")
    parser.add_argument("--condition", default=T2D_CODE, help="condition code")
    parser.add_argument("--lab", default=A1C_CODE, help="lab code")
    parser.add_argument("--lab-min", type=float, default=5.7, help="lab lower bound")
    parser.add_argument("--lab-max", type=float, default=None, help="lab upper bound")
    parser.add_argument("--age-min", type=int, default=18, help="minimum age at first drug")
    parser.add_argument("--age-max", type=int, default=None, help="maximum age at first drug")
    parser.add_argument("--same-day", action="store_true", help="allow the lab on the same day")
    parser.add_argument("--lab-inclusive", action="store_true", help="use >= for the lab bound")
    parser.add_argument("--condition-before-drug", action="store_true", help="condition must start before the drug")
    return parser


def resolve_spec(args) -> CohortSpec:
    if args.spec:
        with open(args.spec, encoding="utf-8") as fh:
            return CohortSpec.from_dict(json.load(fh))
    return CohortSpec(
        drug=args.drug,
        condition=args.condition,
        lab=args.lab,
        lab_min=args.lab_min,
        lab_max=args.lab_max,
        lab_strict=not args.lab_inclusive,
        age_min=args.age_min,
        age_max=args.age_max,
        same_day=args.same_day,
        condition_before_drug=args.condition_before_drug,
    )


def main() -> int:
    args = build_parser().parse_args()
    spec = resolve_spec(args)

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

    print(f"Data:  {os.path.abspath(args.data)}")
    print(f"Out:   {os.path.abspath(args.out)}")
    print(f"Salt:  {salt[:8]}... (stored in {os.path.join(args.out, 'salt.txt')})")
    print(f"Cohort: {spec.to_dict()}")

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
    for name, item in stats["files"].items():
        print(f"      {name}: {item['rows']} rows, {item['kept']} kept, {item['rejected']} rejected")

    print("\n[2/3] Answering the cohort question...")
    api = QueryAPI(db_path, min_cell=args.min_cell, cohort=spec)
    answer = api.research_answer()
    sensitivity = api.sensitivity()
    quasi = api.quasi_identifier_report()
    print(f"      ANSWER = {answer} patients")
    print(
        f"      sensitivity: same-day = {sensitivity.get('same_day_included')}, "
        f"lab inclusive = {sensitivity.get('lab_at_least_min')}, "
        f"condition before drug = {sensitivity.get('condition_before_drug')}"
    )
    print(
        f"      quasi-identifiers: {quasi.get('classes')} classes, "
        f"smallest = {quasi.get('min_class_size')}, "
        f"below k={quasi.get('k')}: {quasi.get('classes_below_k')}"
    )
    api.close()

    shifted_answer = None
    if args.shift_dates:
        print("\n[3/3] Building the date-shifted store and checking the answer...")
        shifted_db = os.path.join(args.out, "store_shifted.db")
        ingest(args.data, shifted_db, salt=salt, shift_dates=True)
        api2 = QueryAPI(shifted_db, min_cell=args.min_cell, cohort=spec)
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
        cohort_spec=spec.to_dict(),
    )
    print(f"\nReport: {report_path}")
    print(f"Store:  {os.path.abspath(db_path)}")
    print(f"Total time: {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
