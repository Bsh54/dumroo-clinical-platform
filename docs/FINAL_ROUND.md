# Final round drill

The final round is a 15-minute live call: explain the code, answer a new
research question, and make a small change.

## 1. Explain the code in one minute

- `run.py` calls `ingest` then `QueryAPI`.
- `ingest` validates each row, writes rejects, normalizes dates, drug names and
  units, pseudonymizes IDs and stores everything in SQLite.
- `QueryAPI.research_answer` builds three CTEs: first drug date, condition,
  lab after the first drug date. It counts distinct patients and applies the
  age rule.
- `QueryAPI.research_count` adds filters and suppression.
- `privacy.py` holds complementary suppression, the subtraction attacker and
  the k-anonymity report.

## 2. Answer a new question

Example: patients 18+ at first lisinopril, with hypertension (59621000), and
at least one HbA1c above 5.7 on a later day.

```bash
python run.py --data data --out out --drug lisinopril --condition 59621000 --lab 4548-4 --lab-min 5.7
```

Expected answer: **297**.

Or with a spec file:

```bash
python run.py --data data --out out --spec specs/lisinopril_hypertension_a1c.json
```

## 3. Make a small change

- Change the age threshold: `--age-min 16` -> 66.
- Include the same-day lab: `--same-day` -> 70.
- Use `>=` for the lab: `--lab-inclusive` -> 68.
- Require the condition before the drug: `--condition-before-drug` -> 66.
- Change the suppression threshold: `--min-cell 5`.
- Add a unit conversion: edit `normalize.convert_value` and add a test.

## 4. Where to look

| Question | File |
|---|---|
| Why was a row rejected? | `pipeline/ingest.py`, `pipeline/rejects.py` |
| How is a drug name normalized? | `pipeline/normalize.py` |
| How is the answer computed? | `pipeline/query.py` `research_answer` |
| How is a small cell hidden? | `pipeline/privacy.py` `suppress_partition` |
| How is the report built? | `pipeline/report.py` |
| How is the cohort configured? | `pipeline/config.py` `CohortSpec` |

## 5. Useful commands

```bash
python -m unittest tests.test_pipeline -v
python demo/demo.py
python tests/make_bad_inputs.py
python -m pipeline.rejects --db out/store.db --reason duplicate --limit 5
```
