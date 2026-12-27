# Mini Clinical Data Platform

## intro
I'm Shadrak Bessanh. This is my clinical data platform. [#files] Four files: {3,539|three thousand five hundred thirty-nine} patients, 35,874 conditions, 371,210 medications, and 1,480,409 observations.

## question
Question: patients 18 or over at first metformin, with type 2 diabetes, and {A1c|A one C} above 5.7 on a later day. [#rules] Age, diagnosis, drug, strict lab rule.

## first-count
We joined and counted. [#72] First count: 72. We used greater than or equal, and did not check the day. [#strict] Strict threshold: 70. [#later] Later day: 66.

## quality
[#dupes] We found duplicates, bad stop dates, missing height and weight, code conflicts. One was real: code {833036|eight three three zero three six} says Captopril, {RxNorm|R X Norm} says acetaminophen and hydrocodone. [#log] Every rejected row is logged.

## pipeline
[#arch] The pipeline has four stages. [#ingest] Ingest reads the four files and drops bad rows into a log. [#normalize] Normalize converts units, dates and drug names. [#pseudo] Pseudonymize replaces identifiers and shifts dates. [#query] Query applies the rules and counts the patients. [#cmd] One command runs it all. [#answer] The answer is 66.

## sensitivity
Other interpretations: [#sens] same day: 70. Threshold 5.7: 68. Diagnosis before metformin: 66. No age filter: 66.

## privacy
Privacy: [#pseudo] we replace identifiers with pseudonyms and shift dates per patient. [#attack] Total: 66. Nonhispanic: 60. Hispanic: 6. One subtraction reveals six. [#hide] We hide both cells. [#k] The k-anonymity report shows 23 classes.

## bad-inputs
Bad inputs: [#unit] 58 millimoles per mole becomes 7.45784 percent. [#date] Impossible date: rejected. [#patient] Unknown patient: rejected. [#dup] Duplicate: rejected. [#age] Age filter: refused.

## outro
One command. Fourteen tests. Sixty-six patients. [#end] The repository and one-page cover design, limits, AI log.
