"""Query API: counts by diagnosis, lab or drug, with small-cell suppression.

The API never returns individual records.  Any count below ``min_cell`` is
refused.  Every query is written to ``query_log`` so a data controller can
audit what was asked.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from .privacy import suppress_partition


class BudgetExceeded(Exception):
    pass


class QueryAPI:
    def __init__(self, db_path: str, min_cell: int = 10, budget: int | None = 100):
        self.db_path = db_path
        self.min_cell = min_cell
        self.budget = budget
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(
            """CREATE TABLE IF NOT EXISTS query_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                researcher TEXT,
                params TEXT NOT NULL,
                count INTEGER,
                suppressed INTEGER NOT NULL,
                reason TEXT
            )"""
        )
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------------
    # Research question
    # ------------------------------------------------------------------
    def research_answer(self) -> int:
        """Patients 18+ at first metformin, type 2 diabetes, HbA1c > 5.7 after.

        The first metformin date is the earliest START of any metformin row.
        The HbA1c must be on a strictly later calendar day.  The diagnosis can
        be on any date.
        """
        sql = """
        WITH first_met AS (
            SELECT patient_id, MIN(start_date) AS first_date
            FROM medications
            WHERE generic = 'metformin'
            GROUP BY patient_id
        ),
        t2d AS (
            SELECT DISTINCT patient_id
            FROM conditions
            WHERE code = '44054006'
        ),
        a1c AS (
            SELECT DISTINCT o.patient_id
            FROM observations o
            JOIN first_met fm ON fm.patient_id = o.patient_id
            WHERE o.code = '4548-4'
              AND o.value > 5.7
              AND o.date > fm.first_date
        )
        SELECT COUNT(*) AS n
        FROM patients p
        JOIN first_met fm ON fm.patient_id = p.patient_id
        JOIN t2d t ON t.patient_id = p.patient_id
        JOIN a1c a ON a.patient_id = p.patient_id
        WHERE (
            CAST(strftime('%Y', fm.first_date) AS INTEGER)
            - CAST(strftime('%Y', p.birth_date) AS INTEGER)
            - (strftime('%m-%d', fm.first_date) < strftime('%m-%d', p.birth_date))
        ) >= 18
        """
        row = self.conn.execute(sql).fetchone()
        return int(row["n"])

    def research_count(
        self,
        gender: str | None = None,
        age_min: int | None = None,
        age_max: int | None = None,
        researcher: str | None = None,
        log: bool = True,
    ) -> dict:
        """Research-question count with optional filters, suppression applied."""
        if self.budget is not None and researcher:
            used = self.conn.execute(
                "SELECT COUNT(*) AS n FROM query_log WHERE researcher = ?", (researcher,)
            ).fetchone()["n"]
            if used >= self.budget:
                raise BudgetExceeded(f"query budget of {self.budget} reached for {researcher}")
        sql = """
        WITH first_met AS (
            SELECT patient_id, MIN(start_date) AS first_date
            FROM medications WHERE generic = 'metformin' GROUP BY patient_id
        ),
        t2d AS (
            SELECT DISTINCT patient_id FROM conditions WHERE code = '44054006'
        ),
        a1c AS (
            SELECT DISTINCT o.patient_id
            FROM observations o JOIN first_met fm ON fm.patient_id = o.patient_id
            WHERE o.code = '4548-4' AND o.value > 5.7 AND o.date > fm.first_date
        ),
        base AS (
            SELECT p.patient_id, p.gender,
                (CAST(strftime('%Y', fm.first_date) AS INTEGER)
                 - CAST(strftime('%Y', p.birth_date) AS INTEGER)
                 - (strftime('%m-%d', fm.first_date) < strftime('%m-%d', p.birth_date))) AS age_at_first
            FROM patients p
            JOIN first_met fm ON fm.patient_id = p.patient_id
            JOIN t2d t ON t.patient_id = p.patient_id
            JOIN a1c a ON a.patient_id = p.patient_id
        )
        SELECT COUNT(*) AS n FROM base WHERE age_at_first >= 18
        """
        params: list = []
        if gender:
            sql += " AND gender = ?"
            params.append(gender)
        if age_min is not None:
            sql += " AND age_at_first >= ?"
            params.append(age_min)
        if age_max is not None:
            sql += " AND age_at_first <= ?"
            params.append(age_max)
        n = int(self.conn.execute(sql, params).fetchone()["n"])
        suppressed = n < self.min_cell
        result = {
            "count": None if suppressed else n,
            "suppressed": suppressed,
            "min_cell": self.min_cell,
            "reason": f"count below {self.min_cell}" if suppressed else None,
        }
        if log:
            self.conn.execute(
                "INSERT INTO query_log(ts, researcher, params, count, suppressed, reason) VALUES (?,?,?,?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    researcher,
                    json.dumps(
                        {"research": True, "gender": gender, "age_min": age_min, "age_max": age_max},
                        sort_keys=True,
                    ),
                    n,
                    1 if suppressed else 0,
                    result["reason"],
                ),
            )
            self.conn.commit()
        return result

    def research_counts_by(self, dimension: str) -> list[dict]:
        if dimension not in ("gender", "race", "ethnicity"):
            raise ValueError("dimension must be gender, race or ethnicity")
        sql = f"""
        WITH first_met AS (
            SELECT patient_id, MIN(start_date) AS first_date
            FROM medications WHERE generic = 'metformin' GROUP BY patient_id
        ),
        t2d AS (SELECT DISTINCT patient_id FROM conditions WHERE code = '44054006'),
        a1c AS (
            SELECT DISTINCT o.patient_id
            FROM observations o JOIN first_met fm ON fm.patient_id = o.patient_id
            WHERE o.code = '4548-4' AND o.value > 5.7 AND o.date > fm.first_date
        )
        SELECT p.{dimension} AS grp, COUNT(*) AS n
        FROM patients p
        JOIN first_met fm ON fm.patient_id = p.patient_id
        JOIN t2d t ON t.patient_id = p.patient_id
        JOIN a1c a ON a.patient_id = p.patient_id
        WHERE (CAST(strftime('%Y', fm.first_date) AS INTEGER)
               - CAST(strftime('%Y', p.birth_date) AS INTEGER)
               - (strftime('%m-%d', fm.first_date) < strftime('%m-%d', p.birth_date))) >= 18
        GROUP BY p.{dimension} ORDER BY n DESC
        """
        rows = self.conn.execute(sql).fetchall()
        counts = {r["grp"]: int(r["n"]) for r in rows}
        total = self.research_answer()
        suppressed = suppress_partition(counts, total=total, min_cell=self.min_cell)
        return [
            {"group": grp, **info}
            for grp, info in suppressed.items()
        ]

    # ------------------------------------------------------------------
    # Generic count
    # ------------------------------------------------------------------
    def _build_count_sql(
        self,
        condition: str | None = None,
        drug: str | None = None,
        lab: str | None = None,
        lab_min: float | None = None,
        lab_max: float | None = None,
        age_min: int | None = None,
        age_max: int | None = None,
        gender: str | None = None,
    ) -> tuple[str, list]:
        where = []
        params: list = []
        joins = ["FROM patients p"]
        if condition:
            joins.append(
                "JOIN (SELECT DISTINCT patient_id FROM conditions WHERE code = ?) c ON c.patient_id = p.patient_id"
            )
            params.append(condition)
        if drug:
            joins.append(
                "JOIN (SELECT patient_id, MIN(start_date) AS first_date FROM medications WHERE generic = ? GROUP BY patient_id) d ON d.patient_id = p.patient_id"
            )
            params.append(drug)
        if lab:
            lab_clause = "SELECT DISTINCT patient_id FROM observations WHERE code = ?"
            params.append(lab)
            if lab_min is not None:
                lab_clause += " AND value >= ?"
                params.append(lab_min)
            if lab_max is not None:
                lab_clause += " AND value <= ?"
                params.append(lab_max)
            joins.append(f"JOIN ({lab_clause}) l ON l.patient_id = p.patient_id")
        if age_min is not None or age_max is not None:
            # Age at first matching event: drug first, then condition, then lab.
            if drug:
                event_expr = "d.first_date"
            elif condition:
                event_expr = "(SELECT MIN(start_date) FROM conditions WHERE patient_id = p.patient_id AND code = ?)"
                params.append(condition)
            elif lab:
                event_expr = "(SELECT MIN(date) FROM observations WHERE patient_id = p.patient_id AND code = ?)"
                params.append(lab)
            else:
                event_expr = "p.birth_date"
            age_expr = (
                f"(CAST(strftime('%Y', {event_expr}) AS INTEGER) - CAST(strftime('%Y', p.birth_date) AS INTEGER)"
                f" - (strftime('%m-%d', {event_expr}) < strftime('%m-%d', p.birth_date)))"
            )
            if age_min is not None:
                where.append(f"{age_expr} >= ?")
                params.append(age_min)
            if age_max is not None:
                where.append(f"{age_expr} <= ?")
                params.append(age_max)
        if gender:
            where.append("p.gender = ?")
            params.append(gender)
        sql = "SELECT COUNT(DISTINCT p.patient_id) AS n " + " ".join(joins)
        if where:
            sql += " WHERE " + " AND ".join(where)
        return sql, params

    def count_patients(
        self,
        condition: str | None = None,
        drug: str | None = None,
        lab: str | None = None,
        lab_min: float | None = None,
        lab_max: float | None = None,
        age_min: int | None = None,
        age_max: int | None = None,
        gender: str | None = None,
        researcher: str | None = None,
        log: bool = True,
    ) -> dict:
        if self.budget is not None and researcher:
            used = self.conn.execute(
                "SELECT COUNT(*) AS n FROM query_log WHERE researcher = ?", (researcher,)
            ).fetchone()["n"]
            if used >= self.budget:
                raise BudgetExceeded(f"query budget of {self.budget} reached for {researcher}")
        sql, params = self._build_count_sql(
            condition, drug, lab, lab_min, lab_max, age_min, age_max, gender
        )
        n = int(self.conn.execute(sql, params).fetchone()["n"])
        suppressed = n < self.min_cell
        result = {
            "count": None if suppressed else n,
            "suppressed": suppressed,
            "min_cell": self.min_cell,
            "reason": f"count below {self.min_cell}" if suppressed else None,
        }
        if log:
            self.conn.execute(
                "INSERT INTO query_log(ts, researcher, params, count, suppressed, reason) VALUES (?,?,?,?,?,?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    researcher,
                    json.dumps(
                        {
                            "condition": condition,
                            "drug": drug,
                            "lab": lab,
                            "lab_min": lab_min,
                            "lab_max": lab_max,
                            "age_min": age_min,
                            "age_max": age_max,
                            "gender": gender,
                        },
                        sort_keys=True,
                    ),
                    n,
                    1 if suppressed else 0,
                    result["reason"],
                ),
            )
            self.conn.commit()
        return result

    def counts_by(
        self,
        dimension: str,
        condition: str | None = None,
        drug: str | None = None,
        lab: str | None = None,
        lab_min: float | None = None,
        lab_max: float | None = None,
        age_min: int | None = None,
        age_max: int | None = None,
        researcher: str | None = None,
    ) -> list[dict]:
        if dimension not in ("gender", "race", "ethnicity"):
            raise ValueError("dimension must be gender, race or ethnicity")
        sql, params = self._build_count_sql(
            condition, drug, lab, lab_min, lab_max, age_min, age_max, None
        )
        # Replace the SELECT and add GROUP BY.  The join structure is kept.
        sql = sql.replace("SELECT COUNT(DISTINCT p.patient_id) AS n", f"SELECT p.{dimension} AS grp, COUNT(DISTINCT p.patient_id) AS n")
        sql += f" GROUP BY p.{dimension} ORDER BY n DESC"
        rows = self.conn.execute(sql, params).fetchall()
        out = []
        for row in rows:
            n = int(row["n"])
            out.append(
                {
                    "group": row["grp"],
                    "count": None if n < self.min_cell else n,
                    "suppressed": n < self.min_cell,
                }
            )
        return out

    def query_log(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM query_log ORDER BY id").fetchall()
        return [dict(r) for r in rows]
