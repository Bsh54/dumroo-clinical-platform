"""Drug name and lab unit normalization."""

from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from .config import A1C_CODE, EGFR_CODE
from .util import mosteller_bsa

GENERIC_MAP_PATH = Path(__file__).parent / "data" / "rxnorm_generic.csv"

LIVER_ENZYMES = frozenset({"6768-6", "1742-6", "1920-8"})


class UnitError(ValueError):
    """A lab row whose unit cannot be normalized to the canonical unit."""

    def __init__(self, reason: str, detail: str):
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


def load_generic_map(path: Path | str | None = None) -> dict[str, str]:
    mapping: dict[str, str] = {}
    source = Path(path) if path else GENERIC_MAP_PATH
    if source.exists():
        with open(source, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                mapping[row["rxcui"].strip()] = row["generic_name"].strip()
    return mapping


def canonical_units(units_by_code: dict[str, Counter]) -> dict[str, str]:
    return {code: counter.most_common(1)[0][0] for code, counter in units_by_code.items()}


def convert_value(
    code: str,
    value: float,
    unit: str,
    canonical: str,
    height_cm: float | None = None,
    weight_kg: float | None = None,
) -> tuple[float, str, str | None]:
    """Return ``(value, canonical_unit, method)`` or raise ``UnitError``."""
    if code == A1C_CODE:
        if unit == "%":
            return value, "%", None
        if unit == "mmol/mol":
            return 0.09148 * value + 2.152, "%", "NGSP = 0.09148 * IFCC + 2.152"
        raise UnitError("unit_not_normalizable", f"{code} {unit}")

    if code == "10834-0":
        if unit == "g/L":
            return value, "g/L", None
        if unit == "g/dL":
            return value * 10.0, "g/L", "g/dL * 10 = g/L"
        raise UnitError("unit_not_normalizable", f"{code} {unit}")

    if code in LIVER_ENZYMES:
        if unit in ("U/L", "[iU]/L"):
            return value, "U/L", None
        raise UnitError("unit_not_normalizable", f"{code} {unit}")

    if code == EGFR_CODE:
        if unit == "mL/min/{1.73_m2}":
            return value, "mL/min/{1.73_m2}", None
        if unit == "mL/min":
            if not height_cm or not weight_kg or height_cm <= 0 or weight_kg <= 0:
                raise UnitError("egfr_no_bsa", "no height/weight for unit conversion")
            bsa = mosteller_bsa(height_cm, weight_kg)
            return (
                value * 1.73 / bsa,
                "mL/min/{1.73_m2}",
                "Mosteller BSA: value * 1.73 / sqrt(height*weight/3600)",
            )
        raise UnitError("unit_not_normalizable", f"{code} {unit}")

    if unit != canonical:
        raise UnitError("unit_not_normalizable", f"{code} {unit} != {canonical}")
    return value, canonical, None
