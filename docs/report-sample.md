# Dumroo Hackathon 3: pipeline report

Generated: 2026-12-27T14:35:58.366109+00:00

## Research answer

**66 patients**

After per-patient date shifting: **66 patients** (unchanged)

## Files

| File | Rows | Kept | Rejected |
|---|---:|---:|---:|
| patients.csv | 3539 | 3539 | 0 |
| conditions.csv | 35874 | 35874 | 0 |
| medications.csv | 371210 | 371140 | 70 |
| observations.csv | 1480409 | 1478879 | 1530 |

## Rejections by reason

| File | Reason | Rows |
|---|---|---:|
| medications | stop_before_start | 70 |
| observations | duplicate | 1249 |
| observations | egfr_no_bsa | 281 |

## Blank values (kept, with rule)

| File | Column | Blank rows |
|---|---|---:|
| patients | SUFFIX | 3477 |
| patients | MAIDEN | 2424 |
| patients | DEATHDATE | 2000 |
| patients | ZIP | 1660 |
| patients | MARITAL | 292 |
| patients | PASSPORT | 104 |
| patients | PREFIX | 60 |
| patients | DRIVERS | 55 |
| conditions | STOP | 22007 |
| medications | REASONCODE | 83270 |
| medications | REASONDESCRIPTION | 83270 |
| medications | STOP | 11819 |
| observations | ENCOUNTER | 69531 |
| observations | UNITS | 51831 |

## Unit normalisation

| Lab code | Conversion | Rows |
|---|---|---:|
| 33914-3 | mL/min->mL/min/{1.73_m2} (Mosteller BSA: value * 1.73 / sqrt(height*weight/3600)) | 14359 |
| 10834-0 | g/dL->g/L (g/dL * 10 = g/L) | 10 |

## Code / description conflicts

| RxNorm code | Description in file | Generic name from RxNorm |
|---|---|---|
| 1359133 | Estrostep Fe 28 Day Pack | ethinyl estradiol / ferrous fumarate / norethindrone |
| 1367439 | NuvaRing 0.12/0.015 MG per 24HR 21 Day Vaginal Ring | ethinyl estradiol / etonogestrel |
| 1605257 | Liletta 52 MG Intrauterine System | levonorgestrel |
| 1856546 | Kyleena 19.5 MG Intrauterine System | levonorgestrel |
| 1946840 | Verzenio 100 MG Oral Tablet | abemaciclib |
| 748856 | Yaz 28 Day Pack | drospirenone / ethinyl estradiol |
| 748879 | Levora 0.15/30 28 Day Pack | ethinyl estradiol / levonorgestrel |
| 748962 | Camila 28 Day Pack | norethindrone |
| 749762 | Seasonique 91 Day Pack | ethinyl estradiol / levonorgestrel |
| 749785 | Ortho Tri-Cyclen 28 Day Pack | ethinyl estradiol / norgestimate |
| 749882 | Norinyl 1+50 28 Day Pack | mestranol / norethindrone |
| 751905 | Trinessa 28 Day Pack | ethinyl estradiol / norgestimate |
| 757594 | Jolivette 28 Day Pack | norethindrone |
| 807283 | Mirena 52 MG Intrauterine System | levonorgestrel |
| 831533 | Errin 28 Day Pack | norethindrone |
| 833036 | Captopril 25 MG Oral Tablet | acetaminophen / hydrocodone |
| 904419 | Alendronic acid 10 MG Oral Tablet | alendronate |
| 978950 | Natazia 28 Day Pack | dienogest / estradiol |
