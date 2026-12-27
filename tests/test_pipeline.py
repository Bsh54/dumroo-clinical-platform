"""Unit tests for the privacy helpers and the real pipeline answer."""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pipeline.privacy import (  # noqa: E402
    differencing_risk,
    recover_by_differencing,
    suppress_partition,
)
from pipeline.query import QueryAPI  # noqa: E402


class PrivacyTests(unittest.TestCase):
    def test_primary_suppression(self):
        out = suppress_partition({"a": 5, "b": 20}, total=None, min_cell=10)
        self.assertTrue(out["a"]["suppressed"])
        self.assertFalse(out["b"]["suppressed"])

    def test_complementary_suppression(self):
        out = suppress_partition({"a": 5, "b": 20}, total=25, min_cell=10)
        self.assertTrue(out["a"]["suppressed"])
        self.assertTrue(out["b"]["suppressed"])

    def test_complementary_not_needed_when_two_small(self):
        out = suppress_partition({"a": 5, "b": 7, "c": 50}, total=62, min_cell=10)
        self.assertTrue(out["a"]["suppressed"])
        self.assertTrue(out["b"]["suppressed"])
        self.assertFalse(out["c"]["suppressed"])

    def test_differencing_risk(self):
        r = differencing_risk(66, 60, min_cell=10)
        self.assertEqual(r["complement"], 6)
        self.assertTrue(r["risky"])

    def test_recover_by_differencing(self):
        recovered = recover_by_differencing([[None, 5], [10, 20]], [15, 30], [20, 25], 45)
        self.assertEqual(recovered, [(0, 0, 10)])


class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = os.path.join(ROOT, "out", "store.db")
        if not os.path.exists(cls.db):
            raise unittest.SkipTest("run run.py first")

    def test_answer_is_66(self):
        api = QueryAPI(self.db, min_cell=10)
        self.assertEqual(api.research_answer(), 66)
        api.close()

    def test_small_count_is_suppressed(self):
        api = QueryAPI(self.db, min_cell=10)
        result = api.research_count(age_min=50)
        self.assertTrue(result["suppressed"])
        self.assertIsNone(result["count"])
        api.close()

    def test_complementary_suppression_on_ethnicity(self):
        api = QueryAPI(self.db, min_cell=10)
        out = {r["group"]: r for r in api.research_counts_by("ethnicity")}
        self.assertTrue(out["hispanic"]["suppressed"])
        self.assertTrue(out["nonhispanic"]["suppressed"])
        api.close()

    def test_sensitivity_table(self):
        api = QueryAPI(self.db, min_cell=10)
        s = api.sensitivity()
        self.assertEqual(s["base"], 66)
        self.assertEqual(s["same_day_included"], 70)
        self.assertEqual(s["lab_at_least_min"], 68)
        self.assertEqual(s["drug_patients"], 215)
        self.assertEqual(s["condition_patients"], 382)
        api.close()

    def test_second_cohort(self):
        from pipeline.config import CohortSpec

        spec = CohortSpec(drug="lisinopril", condition="59621000", lab="4548-4", lab_min=5.7)
        api = QueryAPI(self.db, min_cell=10, cohort=spec)
        self.assertEqual(api.research_answer(), 297)
        api.close()

    def test_spec_file_round_trip(self):
        import json
        from pipeline.config import CohortSpec

        with open(os.path.join(ROOT, "specs", "metformin_t2d_a1c.json"), encoding="utf-8") as fh:
            spec = CohortSpec.from_dict(json.load(fh))
        self.assertEqual(spec.drug, "metformin")
        self.assertEqual(spec.condition, "44054006")
        self.assertEqual(spec.lab_min, 5.7)
        self.assertTrue(spec.lab_strict)

    def test_quasi_identifier_report(self):
        api = QueryAPI(self.db, min_cell=10)
        q = api.quasi_identifier_report()
        self.assertEqual(q["records"], 66)
        self.assertEqual(q["classes"], 23)
        self.assertEqual(q["min_class_size"], 1)
        self.assertEqual(q["classes_below_k"], 19)
        api.close()

    def test_no_original_identifiers_in_patients_table(self):
        import csv
        import sqlite3

        with open(os.path.join(ROOT, "data", "patients.csv"), newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))[:10]
        conn = sqlite3.connect(self.db)
        cols = [r[1] for r in conn.execute("PRAGMA table_info(patients)")]
        for col in ("FIRST", "LAST", "ADDRESS", "SSN", "ZIP", "CITY", "STATE", "COUNTY", "LAT", "LON"):
            self.assertNotIn(col, cols)
        ids = [r["Id"] for r in rows]
        placeholders = ",".join("?" * len(ids))
        n = conn.execute(
            f"SELECT COUNT(*) FROM patients WHERE patient_id IN ({placeholders})", ids
        ).fetchone()[0]
        self.assertEqual(n, 0)
        for (pid,) in conn.execute("SELECT patient_id FROM patients LIMIT 5").fetchall():
            self.assertRegex(pid, r"^P-[0-9a-f]{12}$")
        conn.close()


class ReusableTests(unittest.TestCase):
    def test_tiny_folder_gives_one(self):
        import tempfile
        from pipeline.ingest import ingest

        tiny = os.path.join(ROOT, "tests", "tiny_data")
        with tempfile.TemporaryDirectory() as tmp:
            db = os.path.join(tmp, "store.db")
            ingest(tiny, db, salt="tiny-test", shift_dates=False)
            api = QueryAPI(db, min_cell=10)
            self.assertEqual(api.research_answer(), 1)
            api.close()


if __name__ == "__main__":
    unittest.main()
