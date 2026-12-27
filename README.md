# Mini Clinical Data Platform

Dumroo Hackathon 2026, Problem 3. One command turns the four Synthea CSV files
into a clean, private SQLite store and answers the research question through a
query API.

**Answer on the provided data: 66 patients.**

Demo video: https://files.catbox.moe/il5nc5.mp4 (4K)

1080p copy: https://files.catbox.moe/86w1k3.mp4

One-page note: `docs/ONE-PAGE.pdf`.

## Quick start

Python 3.10 or newer, no third-party packages.

```bash
python run.py --data data --out out
```

The command reads the four CSV files, normalizes dates, drug names and lab
units, replaces patient, encounter and payer IDs with HMAC pseudonyms, writes
every rejected row to `rejects` with a reason, answers the question and writes
`out/report.json` and `out/report.md`.

Optional flags:

```bash
python run.py --data data --out out --shift-dates   # date-shifted store, answer compared
python run.py --data data --out out --min-cell 10   # suppression threshold
python run.py --data data --out out --salt HEX      # fixed pseudonymisation salt
```

The data is not in the repository. Put the four CSV files in `data/`.

## What it does

- **Ingestion**: every rejected or removed row goes to `rejects` with file, row
  number, reason, detail and raw row. On the provided data: 3,539 patients
  kept, 35,874 conditions kept, 371,140 of 371,210 medications kept (70
  `stop_before_start`), 1,478,879 of 1,480,409 observations kept (1,249
  duplicates, 281 eGFR rows without height/weight).
- **Normalization**: dates to `YYYY-MM-DD` (date part as written); RxNorm code
  to generic ingredient (161 codes, 8 manual overrides); one unit per lab test
  (HbA1c `mmol/mol` -> `%`, `g/dL` -> `g/L`, `[iU]/L` -> `U/L`, eGFR `mL/min`
  -> `mL/min/{1.73_m2}` with Mosteller BSA); exact duplicates removed; blank
  values handled with explicit rules.
- **Privacy**: patient, encounter and payer IDs become HMAC-SHA256 pseudonyms.
  Names, addresses, SSN, licence, passport, ZIP, city, state, county and
  coordinates are removed. `--shift-dates` shifts every date of a patient by
  the same offset across all four files; the answer stays 66.
- **Query API**: counts only, never records. Counts below 10 are refused.
  Complementary suppression hides a second cell when a published total would
  reveal the first. Every query is logged; a researcher can be given a budget.

## Research answer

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
| Patients with metformin | 215 |
| Patients with type 2 diabetes | 382 |

Quasi-identifiers (gender, race, ethnicity, 10-year age band) give 23 classes
on the 66 patients, smallest 1; the API releases counts only.

## Query API

```python
from pipeline.query import QueryAPI

api = QueryAPI("out/store.db", min_cell=10)
api.research_answer()                                  # 66
api.research_count(gender="F")                         # 27
api.research_counts_by("ethnicity")                    # complementary suppression
api.count_patients(condition="44054006", drug="metformin", lab="4548-4", lab_min=5.7)
api.query_log()
```

HTTP:

```bash
python api_server.py --db out/store.db --port 8080
curl 'http://127.0.0.1:8080/research'
curl 'http://127.0.0.1:8080/research/count?gender=F'
curl 'http://127.0.0.1:8080/research/by?dimension=ethnicity'
curl 'http://127.0.0.1:8080/count?condition=44054006&drug=metformin&lab=4548-4&lab_min=5.7'
curl 'http://127.0.0.1:8080/log'
```

## Bad inputs

```bash
python tests/make_bad_inputs.py
```

| Bad input | Response |
|---|---|
| HbA1c 58 `mmol/mol` | converted to 7.45784 % and kept |
| HbA1c -1 % | rejected: `negative_value` |
| condition date `2026-02-30` | rejected: `invalid_start_date` |
| medication for unknown patient | rejected: `unknown_patient` |
| exact duplicate observation | rejected: `duplicate` |
| query `age >= 50` (5 patients) | refused: `count below 10` |

The answer stays 66 on the broken copy.

## Tests

```bash
python -m unittest tests.test_pipeline -v
```

## Layout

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
tests/
  test_pipeline.py         unit tests
  make_bad_inputs.py       bad-input demo
  tiny_data/               small reusable fixture
demo/
  demo.py                  terminal demo
  demo.mp4                 recorded demo
docs/
  ONE-PAGE.pdf             one-page design note
videos/dumroo-demo/
  script.md                narration
  scenes.js                explainroo scenes
  video.json               voice, captions, size
```

## Validation

| Target | Patients | Answer | Time |
|---|---:|---:|---:|
| Provided data, default cohort | 3,539 | 66 | ~90 s |
| Provided data, lisinopril + hypertension | 3,539 | 297 | ~90 s |
| External Synthea sample | 14,686 | 187 | ~3.5 min |
| Tiny fixture | 3 | 1 | <1 s |

The cohort is configurable, for example:

```bash
python run.py --data data --out out --drug lisinopril --condition 59621000 --lab 4548-4 --lab-min 5.7
```

## Design choices

- Four-table SQLite store instead of full OMOP or FHIR.
- Complementary suppression and a query log instead of differential privacy
  noise.
- Direct subtraction attacker instead of a full linear-programming attacker.
- HTTP API instead of a web UI.

## AI log

AI drafted the code, tests and this note. What it got wrong and what changed:

- First negative-value rule rejected 482 legitimate T-scores; now code
  `38265-5` may be negative.
- First generic table kept "inert ingredients" and left 8 codes `UNKNOWN`;
  cleaned and added 8 manual overrides.
- First general count did not enforce "HbA1c after first metformin" and
  returned 72 instead of 66; added a dedicated `research_count`.
- First bad-input script read the wrong date and printed 6.1 instead of
  7.45784; fixed with a unique date.
- First HTTP server shared a SQLite connection across threads and crashed;
  fixed with `check_same_thread=False`.
- First version had one 600-line ingest module; refactored into `config`,
  `schema`, `normalize` and `ingest`.
