# Mini Clinical Data Platform: one-page note

## What it is

One command (`python run.py --data data --out out`) turns the four Synthea CSV
files into a clean, private SQLite store and answers the research question:
**66 patients** aged 18+ at first metformin, with type 2 diabetes (SNOMED
44054006), and at least one HbA1c (LOINC 4548-4) above 5.7 % on a strictly
later calendar day than the first metformin start.

## Design

- **Ingest with a rejection log.** Every rejected or removed row goes to
  `rejects` with file, row number, reason, detail and the raw row. Nothing is
  dropped silently. On the provided data: 3,539 patients kept, 35,874
  conditions kept, 371,140 of 371,210 medications kept (70 `stop_before_start`),
  1,478,879 of 1,480,409 observations kept (1,249 duplicates, 281 eGFR rows
  without height/weight).
- **Normalize.** Dates become `YYYY-MM-DD`, taking the date part as written.
  Drug names are mapped from RxNorm codes to generic ingredients (161 codes,
  8 manual overrides). Lab units are unified: HbA1c in %, globulin in g/L,
  liver enzymes in U/L, eGFR in mL/min/1.73 m2 (Mosteller BSA from the
  patient's latest height and weight). Blank STOP means ongoing; blank
  REASONCODE means no reason; blank UNITS is allowed for text and rejected for
  numeric rows.
- **Privacy.** Patient, encounter and payer IDs become deterministic
  HMAC-SHA256 pseudonyms. Names, addresses, SSN, licence, passport, ZIP, city,
  state, county and coordinates are removed. No original identifier appears in
  any output. Bonus: `--shift-dates` shifts every date of a patient by the same
  offset across all four files; the answer stays 66.
- **Query API.** Counts only, never individual records. Any count below 10 is
  refused. Complementary suppression hides a second cell when a published total
  would otherwise reveal the first. Every query is logged; a researcher can be
  given a budget. The HTTP API is standard-library only.

## The research answer

215 patients have metformin, all adults and all type 2 diabetes. 206 have an
HbA1c after the first metformin date; 66 of them have at least one value above
5.7 %. Four patients had a high HbA1c only on the same day and are excluded by
the "later day" rule.

Sensitivity: same-day included 70, HbA1c >= 5.7 68, age 16+ 66, type 2
diabetes before metformin 66, any HbA1c after 206. Quasi-identifiers (gender,
race, ethnicity, 10-year age band) give 23 classes on the 66 patients, smallest
1; the API releases counts only.

## Bad inputs and how the pipeline responds

| Bad input | Response |
|---|---|
| HbA1c 58 `mmol/mol` | converted to 7.45784 % and kept |
| HbA1c -1 % | rejected: `negative_value` |
| condition date `2026-02-30` | rejected: `invalid_start_date` |
| medication for an unknown patient | rejected: `unknown_patient` |
| exact duplicate observation | rejected: `duplicate` |
| query `age >= 50` (5 patients) | refused: count below 10 |

The research answer stays 66 on the broken copy.

## Combined queries

A published total and all but one part reveal the hidden part by subtraction.
Example: total 66, nonhispanic 60, hispanic 6. Publishing 60 reveals 6. Our
query API applies complementary suppression: when one part is below 10, the
smallest other part is hidden too. It also logs every query and can cap a
researcher's query budget, so repeated overlapping queries can be reviewed.
`pipeline/privacy.py` includes a direct subtraction attacker to test a table.

## What we left out and why

- Full OMOP CDM and FHIR: too large for 24 hours; a four-table SQLite store
  with the same rules is enough for the question.
- Differential privacy noise: minimum cell 10 plus complementary suppression is
  simpler to explain and defend. Laplace noise is the next step.
- Full LP attacker: the direct subtraction check catches the common leak; an
  LP that bounds every hidden cell is the extension.
- Web UI: the HTTP API is enough for the demo.

## AI log

AI drafted the code, tests and this note. What it got wrong and what we changed:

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

## Bonus and own feature

- Bonus: per-patient date shifting, answer unchanged (66 -> 66).
- Own feature: complementary suppression plus a subtraction attacker and a
  query log/budget, so the "several queries reveal one person" part is code,
  not only a paragraph.
