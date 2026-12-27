# Architecture

## Data flow

```mermaid
flowchart LR
    A[patients.csv] --> I[ingest]
    B[conditions.csv] --> I
    C[medications.csv] --> I
    D[observations.csv] --> I
    I --> R[rejects]
    I --> S[(store.db)]
    S --> Q[QueryAPI]
    Q --> C1[research_answer]
    Q --> C2[research_count]
    Q --> C3[research_counts_by]
    Q --> C4[count_patients]
    Q --> L[query_log]
    S --> P[report.json / report.md]
```

## Modules

| Module | Responsibility |
|---|---|
| `pipeline/config.py` | Codes, thresholds and the `CohortSpec` dataclass. |
| `pipeline/schema.py` | SQLite tables and indexes. |
| `pipeline/normalize.py` | RxNorm generic names and lab unit conversions. |
| `pipeline/ingest.py` | CSV validation, rejection log, pseudonymization, date shifting. |
| `pipeline/privacy.py` | Small-cell suppression, complementary suppression, subtraction attacker, k-anonymity. |
| `pipeline/query.py` | Count-only query API and cohort queries. |
| `pipeline/report.py` | JSON and Markdown report. |
| `pipeline/rejects.py` | CLI to inspect rejected rows. |
| `run.py` | One-command pipeline entry point. |
| `api_server.py` | Standard-library HTTP query API. |

## Store

- `patients`: one row per patient, pseudonymous ID, birth date, death date, gender, race, ethnicity.
- `conditions`: patient, start/stop date, code, description, encounter pseudonym.
- `medications`: patient, start/stop date, code, generic name, description, payer and encounter pseudonyms.
- `observations`: patient, date, code, description, numeric value, text value, unit, type, encounter pseudonym.
- `rejects`: file, row number, reason, detail, raw row.
- `meta`: salt and date-shift flag.
- `query_log`: created by `QueryAPI`, one row per query.

## Cohort specification

`CohortSpec` describes any question of the form:

> patients aged `age_min` or more at the first `drug`, with `condition`, and at least one `lab` value in `[lab_min, lab_max]` on a later day.

The default is the Dumroo Problem 3 question. A second example is in
`specs/lisinopril_hypertension_a1c.json`. The same engine answers both without
code changes.

## Query path

1. `QueryAPI` builds CTEs for the first drug date, the condition and the lab.
2. The count is computed with parameterized SQL.
3. Counts below `min_cell` are refused.
4. Partitions use complementary suppression.
5. Every query is written to `query_log`.

## Extension points

- Add a new unit conversion in `normalize.convert_value`.
- Add a new cohort in `specs/` or with CLI flags.
- Add a new query dimension in `QueryAPI.research_counts_by`.
- Replace SQLite with another store by keeping the same table names.
