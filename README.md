# Mini Clinical Data Platform

Dumroo Hackathon 2026, Problem 3. A small, working pipeline that turns four
raw Synthea CSV files into one clean, private SQLite store and answers the
research question through a query API.

**Answer on the provided data: 66 patients.**

Demo video: https://files.catbox.moe/w2rry3.mp4

One-page note: `docs/ONE-PAGE.pdf` (also `docs/ONE-PAGE.md`).

## Quick start

Requirements: Python 3.10 or newer. No third-party packages.

```bash
python run.py --data data --out out
```

That single command:

1. reads `patients.csv`, `conditions.csv`, `medications.csv`, `observations.csv`;
2. normalizes dates, drug names and lab units;
3. replaces patient, encounter and payer IDs with stable HMAC pseudonyms;
4. writes every rejected or removed row to the `rejects` table with a reason;
5. answers the research question;
6. writes `out/report.json` and `out/report.md`.

Optional flags:

```bash
python run.py --data data --out out --shift-dates   # also build a date-shifted store and compare the answer
python run.py --data data --out out --min-cell 10   # suppression threshold
python run.py --data data --out out --salt HEX      # fixed pseudonymisation salt
```

The data is not included in the repository. Download the four CSV files from
the link in the problem statement and put them in `data/`.

## What the pipeline does

### 1. Ingestion and rejection log

Every row is checked before it enters the store. A rejected or removed row is
written to `rejects(file, row_number, reason, detail, raw)`.

| File | Rule | Reason |
|---|---|---|
| patients | missing or duplicate `Id`, invalid or future birth date, death before birth | `missing_id`, `duplicate_id`, `invalid_birthdate`, `future_birthdate`, `death_before_birth` |
| conditions | unknown patient, missing code, invalid start/stop, stop before start, exact duplicate | `unknown_patient`, `missing_code`, `invalid_start_date`, `invalid_stop_date`, `stop_before_start`, `duplicate` |
| medications | same as conditions, plus unknown generic name | `unknown_generic` |
| observations | unknown patient, missing code, invalid date, non-numeric value, negative value (except T-score), missing unit on a numeric row, unit that cannot be normalized, exact duplicate | `unknown_patient`, `missing_code`, `invalid_date`, `non_numeric_value`, `negative_value`, `missing_unit`, `unit_not_normalizable`, `duplicate` |

On the provided data:

- patients: 3,539 rows, 3,539 kept, 0 rejected
- conditions: 35,874 rows, 35,874 kept, 0 rejected
- medications: 371,210 rows, 371,140 kept, 70 rejected (`stop_before_start`)
- observations: 1,480,409 rows, 1,478,879 kept, 1,530 rejected
  - 1,249 exact duplicates
  - 281 eGFR rows in `mL/min` with no height/weight to convert them

### Research answer and sensitivity

215 patients have metformin, all adults and all type 2 diabetes. 206 have an
HbA1c after the first metformin date; 66 of them have at least one value above
5.7 %. Four patients had a high HbA1c only on the same day and are excluded by
the "later day" rule.

| Variant | Patients |
|---|---:|
| Base (strictly later day, > 5.7, age 18+) | 66 |
| Same-day HbA1c included | 70 |
| HbA1c >= 5.7 instead of > 5.7 | 68 |
| Age 16+ instead of 18+ | 66 |
| Type 2 diabetes diagnosis before first metformin | 66 |
| Any HbA1c after first metformin (no threshold) | 206 |
| No age filter | 66 |
| Patients with metformin | 215 |
| Patients with type 2 diabetes | 382 |

The answer is stable on age and on the diagnosis date. The two rules that move
it are the "strictly later day" rule (4 patients) and the strict `> 5.7`
threshold (2 patients).

Quasi-identifier check: on the 66 patients, grouping by gender, race,
ethnicity and 10-year age band gives 23 equivalence classes, the smallest with
1 patient and 19 classes below k = 5. The API releases counts only, not
records, and refuses counts below 10; this table is the risk if record-level
data were ever released.

### 2. Normalization

- **Dates**: every date becomes `YYYY-MM-DD`. Timestamps are cut to their
  calendar date as written, with no timezone conversion.
- **Generic drug names**: the RxNorm code is mapped to its ingredient(s) with a
  shipped table (`pipeline/data/rxnorm_generic.csv`, 161 codes). Eight codes
  without an ingredient in RxNorm were filled by hand. The code is trusted over
  the free-text description; 18 code/description mismatches are reported, most
  are brand names. One is a real conflict: code `833036` is labelled
  "Captopril 25 MG Oral Tablet" in the file but RxNorm says acetaminophen /
  hydrocodone. The code wins and the conflict is in the report.
- **One unit per lab test**: the canonical unit is the most common unit for
  each LOINC code. Conversions:
  - HbA1c `4548-4`: `%` stays; `mmol/mol` is converted with
    `NGSP = 0.09148 * IFCC + 2.152`.
  - Globulin `10834-0`: `g/dL` -> `g/L` (x10).
  - Liver enzymes `6768-6`, `1742-6`, `1920-8`: `[iU]/L` -> `U/L`.
  - eGFR `33914-3`: `mL/min` -> `mL/min/{1.73_m2}` using the Mosteller BSA
    formula and the patient's latest height and weight before the test.
- **Duplicates**: exact duplicate rows are removed, first occurrence kept.
- **Blank values**: blank `STOP` means ongoing; blank `REASONCODE` means no
  reason recorded; blank `ENCOUNTER` means no encounter linked; blank `UNITS`
  is allowed for text observations and rejected for numeric ones. Counts per
  column are in `out/report.md`.

### 3. Privacy

- Patient, encounter and payer IDs are replaced by deterministic HMAC-SHA256
  pseudonyms (`P-`, `E-`, `PAY-`, first 12 hex characters). The salt is stored
  in `out/salt.txt` and can be fixed with `--salt`.
- Names, addresses, SSN, driver licence, passport, ZIP, city, state, county,
  latitude and longitude are removed. They are not needed by any query.
- The store contains no original identifier and no free-text name or address.
- **Date shifting (bonus)**: `--shift-dates` shifts every date of a patient by
  the same deterministic offset in days across all four files. The research
  answer is recomputed on the shifted store and compared: 66 before, 66 after.

### 4. Query API

Python:

```python
from pipeline.query import QueryAPI

api = QueryAPI("out/store.db", min_cell=10)
api.research_answer()                                  # 66
api.research_count(gender="F")                         # 27
api.research_counts_by("ethnicity")                    # complementary suppression
api.count_patients(condition="44054006", drug="metformin", lab="4548-4", lab_min=5.7)
api.query_log()
```

HTTP (standard library only):

```bash
python api_server.py --db out/store.db --port 8080
curl 'http://127.0.0.1:8080/research'
curl 'http://127.0.0.1:8080/research/count?gender=F'
curl 'http://127.0.0.1:8080/research/by?dimension=ethnicity'
curl 'http://127.0.0.1:8080/count?condition=44054006&drug=metformin&lab=4548-4&lab_min=5.7'
curl 'http://127.0.0.1:8080/log'
```

Rules:

- No individual record is ever returned, only counts.
- Any count below `min_cell` (default 10) is refused.
- **Complementary suppression**: if a published total and all but one part are
  known, the hidden part is one subtraction away. When one part of a partition
  is suppressed, the smallest other part is suppressed too. Example: by
  ethnicity, nonhispanic = 60 and hispanic = 6 with a published total of 66.
  Without complementary suppression, 66 - 60 = 6 reveals the small cell. With
  it, both cells are hidden.
- Every query is written to `query_log` with its parameters, count and
  suppression flag. A researcher can be given a query budget (default 100).

### 5. Bad inputs

```bash
python tests/make_bad_inputs.py
```

The script copies the data folder, appends five bad rows and runs the pipeline:

| Bad input | Response |
|---|---|
| HbA1c 58 `mmol/mol` | converted to 7.45784 % and kept |
| HbA1c -1 % | rejected: `negative_value` |
| condition date `2026-02-30` | rejected: `invalid_start_date` |
| medication for unknown patient | rejected: `unknown_patient` |
| exact duplicate observation | rejected: `duplicate` |
| query `age >= 50` (5 patients) | refused: `count below 10` |

The research answer stays 66 on the broken copy.

### 6. Tests

```bash
python -m unittest tests.test_pipeline -v
```

### 7. Demo

```bash
python demo/demo.py
```

Prints the answer, the breakdown, suppression, the differencing attack, the
date-shifting check and the query log.

## Project layout

```
run.py                     one command
api_server.py              HTTP query API
pipeline/
  config.py                codes, thresholds, CohortSpec
  schema.py                SQLite tables and indexes
  normalize.py             RxNorm generic names and unit conversions
  ingest.py                CSV -> SQLite, rules and rejection log
  query.py                 counts, cohort answer, suppression, query log
  privacy.py               complementary suppression, attacker, k-anonymity
  report.py                report.json and report.md
  rejects.py               CLI to inspect rejected rows
  util.py                  dates, HMAC IDs, BSA, fallback generic names
  data/rxnorm_generic.csv  RxNorm code -> generic ingredient table
specs/
  metformin_t2d_a1c.json   default cohort
  lisinopril_hypertension_a1c.json  second cohort example
tests/
  test_pipeline.py         unit tests
  make_bad_inputs.py       bad-input demo
  tiny_data/               small reusable fixture
  other_targets/           external Synthea sample
demo/demo.py               terminal demo
docs/
  ONE-PAGE.md / .pdf       one-page design note
  ARCHITECTURE.md          modules, schema and data flow
  THREAT_MODEL.md          assets, adversaries, controls, residual risks
  report-sample.md         generated report example
Makefile
pyproject.toml
LICENSE
```

## Other cohorts and targets

The cohort is configurable. The default is the Problem 3 question. A second
example on the same data:

```bash
python run.py --data data --out out --drug lisinopril --condition 59621000 --lab 4548-4 --lab-min 5.7
```

That answers: patients 18+ at first lisinopril, with hypertension (SNOMED
59621000), and at least one HbA1c above 5.7 on a later day. Answer: **297**.
The same question can be passed as a JSON file with `--spec`.

The pipeline was also run on an external Synthea sample from Hugging Face
(`george-essam-ai/synthea-healthcare-dataset`): 14,686 patients, 161,014
conditions, 530,681 medications and 2,490,591 observations. It completed in
about 3.5 minutes and answered the default question with **187** patients.
The tiny fixture in `tests/tiny_data` answers 1.

## What we left out and why

- **Full OMOP CDM / FHIR**: the standard models are large. A four-table SQLite
  store with the same normalization rules is enough for the question and fits
  in one command.
- **Differential privacy noise**: the brief asks for a minimum cell of 10 and
  an explanation for combined queries. Complementary suppression and a query
  log are simpler and easier to defend than adding noise to every count. A
  Laplace mechanism is the next step if the API is opened to many researchers.
- **Full linear-programming attacker**: `recover_by_differencing` catches
  direct row/column subtraction. An LP attacker that bounds every hidden cell
  is the natural extension (see the references in the one-page note).
- **Web UI**: not needed for the question. The HTTP API is enough for a demo.

## AI log

AI was used to draft the code, the tests and this note. What it got wrong and
what we changed:

- The first negative-value rule rejected 482 legitimate T-scores. Fixed by
  allowing negative values for code `38265-5`.
- The first generic-name table kept "inert ingredients" and left 8 codes as
  `UNKNOWN`. Fixed by cleaning the names and adding 8 manual overrides.
- The first general `count_patients` did not enforce "HbA1c after first
  metformin", so it returned 72 instead of 66. Added a dedicated
  `research_count` with the exact temporal rule.
- The first bad-input script read the wrong date and printed 6.1 instead of
  7.45784 for the converted HbA1c. Fixed with a unique date.
- The first HTTP server used a SQLite connection from several threads and
  crashed. Fixed with `check_same_thread=False`.
- The first version had one 600-line ingest module. Refactored into
  `config`, `schema`, `normalize` and `ingest` so the rules are testable and
  the cohort is configurable.
