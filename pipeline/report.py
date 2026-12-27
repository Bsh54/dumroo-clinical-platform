"""Write the machine-readable and human-readable pipeline report."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone


def write_report(
    out_dir: str,
    stats: dict,
    answer: int,
    shifted_answer: int | None = None,
    query_log: list[dict] | None = None,
    input_hashes: dict[str, str] | None = None,
    sensitivity: dict | None = None,
    quasi_identifiers: dict | None = None,
    cohort_spec: dict | None = None,
) -> str:
    os.makedirs(out_dir, exist_ok=True)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "cohort_spec": cohort_spec or {},
        "answer": answer,
        "shifted_answer": shifted_answer,
        "answer_preserved_after_date_shift": (
            None if shifted_answer is None else shifted_answer == answer
        ),
        "input_sha256": input_hashes or {},
        "sensitivity": sensitivity or {},
        "quasi_identifier_report": quasi_identifiers or {},
        "files": stats["files"],
        "reject_reasons": stats["reject_reasons"],
        "blanks": stats["blanks"],
        "unit_conversions": stats["unit_conversions"],
        "generic_conflicts": stats["generic_conflicts"],
        "canonical_units": stats.get("canonical_units", {}),
        "query_log": query_log or [],
    }
    json_path = os.path.join(out_dir, "report.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=2, sort_keys=True)

    lines = []
    lines.append("# Dumroo Hackathon 3: pipeline report")
    lines.append("")
    lines.append(f"Generated: {report['generated_at']}")
    lines.append("")
    lines.append("## Research answer")
    lines.append("")
    if cohort_spec:
        lines.append(
            "Cohort: drug `{drug}`, condition `{condition}`, lab `{lab}` "
            "with bounds [{lab_min}, {lab_max}], age >= {age_min}.".format(
                drug=cohort_spec.get("drug"),
                condition=cohort_spec.get("condition"),
                lab=cohort_spec.get("lab"),
                lab_min=cohort_spec.get("lab_min"),
                lab_max=cohort_spec.get("lab_max"),
                age_min=cohort_spec.get("age_min"),
            )
        )
        lines.append("")
    lines.append(f"**{answer} patients**")
    lines.append("")
    if shifted_answer is not None:
        lines.append(
            f"After per-patient date shifting: **{shifted_answer} patients** "
            f"({'unchanged' if shifted_answer == answer else 'CHANGED'})"
        )
        lines.append("")
    if sensitivity:
        lines.append("## Sensitivity of the answer")
        lines.append("")
        lines.append("| Variant | Patients |")
        lines.append("|---|---:|")
        for name, n in sensitivity.items():
            lines.append(f"| {name} | {n} |")
        lines.append("")
    if quasi_identifiers:
        lines.append("## Quasi-identifier check")
        lines.append("")
        lines.append(
            f"{quasi_identifiers.get('records', 0)} patients, "
            f"{quasi_identifiers.get('classes', 0)} equivalence classes on "
            f"{', '.join(quasi_identifiers.get('quasi_identifiers', []))}; "
            f"smallest class = {quasi_identifiers.get('min_class_size', 0)}, "
            f"classes below k={quasi_identifiers.get('k', 5)}: "
            f"{quasi_identifiers.get('classes_below_k', 0)}. "
            "The API releases counts only, not records."
        )
        lines.append("")
    lines.append("## Files")
    lines.append("")
    lines.append("| File | Rows | Kept | Rejected |")
    lines.append("|---|---:|---:|---:|")
    for name, s in stats["files"].items():
        lines.append(f"| {name}.csv | {s['rows']} | {s['kept']} | {s['rejected']} |")
    lines.append("")
    if input_hashes:
        lines.append("## Input SHA-256")
        lines.append("")
        lines.append("| File | SHA-256 |")
        lines.append("|---|---|")
        for name, digest in input_hashes.items():
            lines.append(f"| {name} | `{digest}` |")
        lines.append("")
    lines.append("## Rejections by reason")
    lines.append("")
    lines.append("| File | Reason | Rows |")
    lines.append("|---|---|---:|")
    for file, reasons in stats["reject_reasons"].items():
        for reason, n in sorted(reasons.items()):
            lines.append(f"| {file} | {reason} | {n} |")
    lines.append("")
    lines.append("## Blank values (kept, with rule)")
    lines.append("")
    lines.append("| File | Column | Blank rows |")
    lines.append("|---|---|---:|")
    for file, cols in stats["blanks"].items():
        for col, n in sorted(cols.items(), key=lambda x: -x[1]):
            lines.append(f"| {file} | {col} | {n} |")
    lines.append("")
    lines.append("## Unit normalisation")
    lines.append("")
    if stats["unit_conversions"]:
        lines.append("| Lab code | Conversion | Rows |")
        lines.append("|---|---|---:|")
        for code, convs in stats["unit_conversions"].items():
            for conv, n in convs.items():
                lines.append(f"| {code} | {conv} | {n} |")
    else:
        lines.append("No unit conversion was needed.")
    lines.append("")
    lines.append("## Code / description conflicts")
    lines.append("")
    if stats["generic_conflicts"]:
        lines.append("| RxNorm code | Description in file | Generic name from RxNorm |")
        lines.append("|---|---|---|")
        for c in stats["generic_conflicts"]:
            lines.append(f"| {c['code']} | {c['description']} | {c['generic']} |")
    else:
        lines.append("None.")
    lines.append("")
    md_path = os.path.join(out_dir, "report.md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return json_path
