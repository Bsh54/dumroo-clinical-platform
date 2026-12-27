"""Inspect the rejection log."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description="Show rejected rows")
    parser.add_argument("--db", default="out/store.db")
    parser.add_argument("--file", default=None, help="patients, conditions, medications or observations")
    parser.add_argument("--reason", default=None, help="rejection reason")
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--raw", action="store_true", help="print the raw row")
    args = parser.parse_args()

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row
    sql = "SELECT file, row_number, reason, detail, raw FROM rejects WHERE 1=1"
    params: list = []
    if args.file:
        sql += " AND file = ?"
        params.append(args.file)
    if args.reason:
        sql += " AND reason = ?"
        params.append(args.reason)
    sql += " ORDER BY id LIMIT ?"
    params.append(args.limit)
    rows = conn.execute(sql, params).fetchall()
    for row in rows:
        item = {
            "file": row["file"],
            "row_number": row["row_number"],
            "reason": row["reason"],
            "detail": row["detail"],
        }
        if args.raw:
            item["raw"] = json.loads(row["raw"])
        print(json.dumps(item, ensure_ascii=False))
    total = conn.execute("SELECT COUNT(*) FROM rejects").fetchone()[0]
    print(f"shown: {len(rows)} of {total}")
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
