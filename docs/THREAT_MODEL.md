# Threat model

## Assets

- Patient identity: names, addresses, SSN, licence, passport, ZIP, city, state, county, coordinates.
- Sensitive facts: diagnoses, prescriptions, lab values, dates of care.
- Linkability: the ability to join a patient's records across the four files.

## Adversaries

1. **Curious researcher** with access to the count API.
2. **Attacker with auxiliary data** who knows a patient's gender, race, ethnicity and approximate age.
3. **Malicious insider** who can read the store.
4. **Bad input** from an upstream system: wrong unit, impossible date, unknown patient, duplicate row.

## Controls

| Risk | Control |
|---|---|
| Direct identifiers in outputs | Names and addresses removed; patient, encounter and payer IDs replaced by HMAC-SHA256 pseudonyms. |
| Re-identification from dates | Optional per-patient date shift across all four files; answer verified unchanged. |
| Small counts | Counts below 10 refused. |
| Subtraction from totals | Complementary suppression hides a second cell when a published total would reveal the first. |
| Repeated overlapping queries | Every query logged; optional budget per researcher. |
| Bad rows silently dropped | Every rejected or removed row written to `rejects` with a reason. |
| Unit mixing | One canonical unit per lab code; unconvertible rows rejected. |
| Drug name ambiguity | RxNorm code mapped to generic ingredient; code/description conflicts reported. |
| Input tampering | SHA-256 of each input file stored in the report. |

## Residual risks

- No differential privacy noise: repeated queries can still approximate small
  cells over time. The query log and budget make this auditable.
- Date shifting is deterministic from the salt; an attacker with the salt and
  the original dates can reverse it.
- Quasi-identifiers are not generalized in the store; the API releases counts
  only, and the k-anonymity report shows the risk if records were released.
- The subtraction attacker catches direct row/column recovery, not a full
  linear-programming attacker.

## Assumptions

- The salt is kept with the data controller, not published with the dataset.
- The query API is the only release channel.
- The input files follow the Synthea CSV layout.
