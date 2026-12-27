"""Count-only query API with small-cell suppression and an audit log."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone

from .config import CohortSpec, DEFAULT_COHORT
from .privacy import k_anonymity_report, suppress_partition


class BudgetExceeded(Exception):
    pass


def _age_expr(event: str, birth: str = "p.birth_date") -> str:
    return (
        f"(CAST(strftime('%Y', {event}) AS INTEGER) - CAST(strftime('%Y', {birth}) AS INTEGER)"
        f" - (strftime('%m-%d', {event}) < strftime('%m-%d', {birth})))"
    )


class QueryAPI:
    def __init__(
        self,
        db_path: str,
        min_cell: int = 10,
        budget: int | None = 100,
        cohort: CohortSpec | None = None,
    ):
        self.db_path = db_path
        self.min_cell = min_cell
        self.budget = budget
        self.cohort = cohort or DEFAULT_COHORT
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

    def _check_budget(self, researcher: str | None) -> None:
        if self.budget is None or not researcher:
            return
        used = self.conn.execute(
            "SELECT COUNT(*) AS n FROM query_log WHERE researcher = ?", (researcher,)
        ).fetchone()["n"]
        if used >= self.budget:
            raise BudgetExceeded(f"query budget of {self.budget} reached for {researcher}")

    def _log_query(self, researcher, params: dict, count: int, suppressed: bool, reason) -> None:
        self.conn.execute(
            "INSERT INTO query_log(ts, researcher, params, count, suppressed, reason) VALUES (?,?,?,?,?,?)",
            (
                datetime.now(timezone.utc).isoformat(),
                researcher,
                json.dumps(params, sort_keys=True),
                count,
                1 if suppressed else 0,
                reason,
            ),
        )
        self.conn.commit()

    def _result(self, count: int) -> dict:
        suppressed = count < self.min_cell
        return {
            "count": None if suppressed else count,
            "suppressed": suppressed,
            "min_cell": self.min_cell,
            "reason": f"count below {self.min_cell}" if suppressed else None,
        }

    def _cohort_ctes(self, spec: CohortSpec) -> tuple[str, list]:
        lab_ops = [f"o.code = ?"]
        params: list = [spec.drug, spec.condition, spec.lab]
        if spec.lab_min is not None:
            lab_ops.append(f"o.value {'>' if spec.lab_strict else '>='} ?")
            params.append(spec.lab_min)
        if spec.lab_max is not None:
            lab_ops.append("o.value <= ?")
            params.append(spec.lab_max)
        date_op = ">=" if spec.same_day else ">"
        if spec.condition_before_drug:
            condition_cte = """
            condition AS (
                SELECT DISTINCT c.patient_id
                FROM conditions c JOIN first_drug fd ON fd.patient_id = c.patient_id
                WHERE c.code = ? AND c.start_date <= fd.first_date
            )
            """
        else:
            condition_cte = "condition AS (SELECT DISTINCT patient_id FROM conditions WHERE code = ?)"
        ctes = f"""
        WITH first_drug AS (
            SELECT patient_id, MIN(start_date) AS first_date
            FROM medications WHERE generic = ? GROUP BY patient_id
        ),
        {condition_cte},
        lab AS (
            SELECT DISTINCT o.patient_id
            FROM observations o JOIN first_drug fd ON fd.patient_id = o.patient_id
            WHERE {' AND '.join(lab_ops)} AND o.date {date_op} fd.first_date
        )
        """
        return ctes, params

    def _cohort_where(self, spec: CohortSpec) -> tuple[str, list]:
        age = _age_expr("fd.first_date")
        clauses = [f"{age} >= ?"]
        params: list = [spec.age_min]
        if spec.age_max is not None:
            clauses.append(f"{age} <= ?")
            params.append(spec.age_max)
        return " AND ".join(clauses), params

    def research_answer(self, spec: CohortSpec | None = None) -> int:
        spec = spec or self.cohort
        ctes, params = self._cohort_ctes(spec)
        where, where_params = self._cohort_where(spec)
        sql = ctes + f"""
        SELECT COUNT(*) AS n
        FROM patients p
        JOIN first_drug fd ON fd.patient_id = p.patient_id
        JOIN condition c ON c.patient_id = p.patient_id
        JOIN lab l ON l.patient_id = p.patient_id
        WHERE {where}
        """
        return int(self.conn.execute(sql, params + where_params).fetchone()["n"])

    def research_count(
        self,
        spec: CohortSpec | None = None,
        gender: str | None = None,
        age_min: int | None = None,
        age_max: int | None = None,
        researcher: str | None = None,
        log: bool = True,
    ) -> dict:
        spec = spec or self.cohort
        self._check_budget(researcher)
        ctes, params = self._cohort_ctes(spec)
        where, where_params = self._cohort_where(spec)
        sql = ctes + f"""
        , base AS (
            SELECT p.patient_id, p.gender, {_age_expr('fd.first_date')} AS age_at_first
            FROM patients p
            JOIN first_drug fd ON fd.patient_id = p.patient_id
            JOIN condition c ON c.patient_id = p.patient_id
            JOIN lab l ON l.patient_id = p.patient_id
            WHERE {where}
        )
        SELECT COUNT(*) AS n FROM base WHERE 1=1
        """
        params = params + where_params
        if gender:
            sql += " AND gender = ?"
            params.append(gender)
        if age_min is not None:
            sql += " AND age_at_first >= ?"
            params.append(age_min)
        if age_max is not None:
            sql += " AND age_at_first <= ?"
            params.append(age_max)
        count = int(self.conn.execute(sql, params).fetchone()["n"])
        result = self._result(count)
        if log:
            self._log_query(
                researcher,
                {
                    "research": True,
                    "cohort": spec.to_dict(),
                    "gender": gender,
                    "age_min": age_min,
                    "age_max": age_max,
                },
                count,
                result["suppressed"],
                result["reason"],
            )
        return result

    def research_counts_by(self, dimension: str, spec: CohortSpec | None = None) -> list[dict]:
        if dimension not in ("gender", "race", "ethnicity"):
            raise ValueError("dimension must be gender, race or ethnicity")
        spec = spec or self.cohort
        ctes, params = self._cohort_ctes(spec)
        where, where_params = self._cohort_where(spec)
        sql = ctes + f"""
        SELECT p.{dimension} AS grp, COUNT(*) AS n
        FROM patients p
        JOIN first_drug fd ON fd.patient_id = p.patient_id
        JOIN condition c ON c.patient_id = p.patient_id
        JOIN lab l ON l.patient_id = p.patient_id
        WHERE {where}
        GROUP BY p.{dimension} ORDER BY n DESC
        """
        rows = self.conn.execute(sql, params + where_params).fetchall()
        counts = {row["grp"]: int(row["n"]) for row in rows}
        suppressed = suppress_partition(counts, total=self.research_answer(spec), min_cell=self.min_cell)
        return [{"group": group, **info} for group, info in suppressed.items()]

    def sensitivity(self, spec: CohortSpec | None = None) -> dict:
        spec = spec or self.cohort
        return {
            "base": self.research_answer(spec),
            "same_day_included": self.research_answer(replace(spec, same_day=True)),
            "lab_at_least_min": self.research_answer(replace(spec, lab_strict=False)),
            "age_min_minus_2": self.research_answer(replace(spec, age_min=max(0, spec.age_min - 2))),
            "condition_before_drug": self.research_answer(replace(spec, condition_before_drug=True)),
            "any_lab_after": self.research_answer(replace(spec, lab_min=None, lab_max=None)),
            "no_age_filter": self.research_answer(replace(spec, age_min=0, age_max=None)),
            "drug_patients": int(
                self.conn.execute(
                    "SELECT COUNT(DISTINCT patient_id) AS n FROM medications WHERE generic = ?",
                    (spec.drug,),
                ).fetchone()["n"]
            ),
            "condition_patients": int(
                self.conn.execute(
                    "SELECT COUNT(DISTINCT patient_id) AS n FROM conditions WHERE code = ?",
                    (spec.condition,),
                ).fetchone()["n"]
            ),
        }

    def quasi_identifier_report(self, spec: CohortSpec | None = None) -> dict:
        spec = spec or self.cohort
        ctes, params = self._cohort_ctes(spec)
        where, where_params = self._cohort_where(spec)
        sql = ctes + f"""
        SELECT p.gender, p.race, p.ethnicity, {_age_expr('fd.first_date')} AS age
        FROM patients p
        JOIN first_drug fd ON fd.patient_id = p.patient_id
        JOIN condition c ON c.patient_id = p.patient_id
        JOIN lab l ON l.patient_id = p.patient_id
        WHERE {where}
        """
        rows = [dict(row) for row in self.conn.execute(sql, params + where_params).fetchall()]
        for row in rows:
            age = int(row["age"])
            row["age_band"] = f"{(age // 10) * 10}-{(age // 10) * 10 + 9}"
        return k_anonymity_report(rows, ["gender", "race", "ethnicity", "age_band"], k=5)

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
            age_expr = _age_expr(event_expr)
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
        self._check_budget(researcher)
        sql, params = self._build_count_sql(
            condition, drug, lab, lab_min, lab_max, age_min, age_max, gender
        )
        count = int(self.conn.execute(sql, params).fetchone()["n"])
        result = self._result(count)
        if log:
            self._log_query(
                researcher,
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
                count,
                result["suppressed"],
                result["reason"],
            )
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
        sql = sql.replace(
            "SELECT COUNT(DISTINCT p.patient_id) AS n",
            f"SELECT p.{dimension} AS grp, COUNT(DISTINCT p.patient_id) AS n",
        )
        sql += f" GROUP BY p.{dimension} ORDER BY n DESC"
        rows = self.conn.execute(sql, params).fetchall()
        return [
            {
                "group": row["grp"],
                "count": None if int(row["n"]) < self.min_cell else int(row["n"]),
                "suppressed": int(row["n"]) < self.min_cell,
            }
            for row in rows
        ]

    def query_log(self) -> list[dict]:
        rows = self.conn.execute("SELECT * FROM query_log ORDER BY id").fetchall()
        return [dict(row) for row in rows]
