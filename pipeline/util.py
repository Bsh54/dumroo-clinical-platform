"""Small helpers shared by the pipeline."""

from __future__ import annotations

import csv
import hashlib
import hmac
import json
import math
import re
from datetime import date


def parse_date(value: str | None) -> date | None:
    """Parse a calendar date or an ISO timestamp.

    The brief says to use the calendar dates as written in the files.  Some
    files store ``YYYY-MM-DD`` and others ``YYYY-MM-DDTHH:MM:SSZ``.  We always
    keep the date part, with no timezone conversion.
    """
    if value is None:
        return None
    s = value.strip()
    if not s:
        return None
    if len(s) >= 10:
        s = s[:10]
    return date.fromisoformat(s)


def age_on(birth: date, day: date) -> int:
    """Age in completed years on a given day."""
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def stable_id(salt: str, prefix: str, value: str) -> str:
    """Deterministic made-up identifier (HMAC-SHA256, first 12 hex chars)."""
    digest = hmac.new(
        salt.encode("utf-8"), f"{prefix}:{value}".encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return f"{prefix}-{digest[:12]}"


def read_csv(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def json_dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def safe_float(value: str | None) -> float | None:
    if value is None:
        return None
    s = value.strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def mosteller_bsa(height_cm: float, weight_kg: float) -> float:
    """Body surface area in m^2 (Mosteller formula)."""
    return math.sqrt(height_cm * weight_kg / 3600.0)


def generic_from_description(description: str) -> str:
    """Fallback generic name when a drug code is not in the mapping table.

    It strips doses, units and dosage forms and keeps the first ingredient.
    The shipped mapping table covers every code in the provided data; this is
    only for a new folder with unseen codes.
    """
    s = description.lower()
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\b\d+(?:\.\d+)?\s*(?:mg|ml|unt|actuat|hr|%|g)\b", " ", s)
    s = re.sub(r"\b(?:oral|tablet|capsule|injection|solution|suspension|inhaler|spray|cream|patch|implant|system|pack|day|extended|release|delayed|chewable|prefilled|syringe|injectable|topical|inhalant|mucosal|metered|dose|dry|powder|vaginal|ring|intrauterine|auto-injector|pen|injector)\b", " ", s)
    s = re.sub(r"[^a-z0-9/ ]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if not s:
        return "unknown"
    return s.split("/")[0].strip().split()[0]
