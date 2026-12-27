"""Ingest the four CSV files into one SQLite store.

Rules are explicit and every rejected or removed row is written to the
``rejects`` table with a reason.  Nothing is dropped silently.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

from .util import (
    age_on,
    generic_from_description,
    mosteller_bsa,
    parse_date,
    safe_float,
    stable_id,
)

A1C_CODE = "4548-4"
T2D_CODE = "44054006"
METFORMIN = "metformin"
HEIGHT_CODE = "8302-2"
WEIGHT_CODE = "29463-7"
EGFR_CODE = "33914-3"

GENERIC_MAP_PATH = Path(__file__).parent / "data" / "rxnorm_generic.csv"

SCHEMA = """
CREATE TABLE patients (
    patient_id TEXT PRIMARY KEY,
    birth_date TEXT NOT NULL,
    death_date TEXT,
    gender TEXT,
    race TEXT,
    ethnicity TEXT
);
CREATE TABLE conditions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    start_date TEXT NOT NULL,
    stop_date TEXT,
    code TEXT NOT NULL,
    description TEXT,
    encounter_id TEXT
);
CREATE TABLE medications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    start_date TEXT NOT NULL,
    stop_date TEXT,
    code TEXT NOT NULL,
    generic TEXT NOT NULL,
    description TEXT,
    payer_id TEXT,
    encounter_id TEXT
);
CREATE TABLE observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id TEXT NOT NULL,
    date TEXT NOT NULL,
    code TEXT NOT NULL,
    description TEXT,
    value REAL,
    value_text TEXT,
    unit TEXT,
    type TEXT,
    encounter_id TEXT
);
CREATE TABLE rejects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT,
    raw TEXT
);
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

INDEXES = """
CREATE INDEX idx_conditions_patient ON conditions(patient_id);
CREATE INDEX idx_conditions_code ON conditions(code);
CREATE INDEX idx_medications_patient ON medications(patient_id);
CREATE INDEX idx_medications_generic ON medications(generic);
CREATE INDEX idx_observations_patient ON observations(patient_id);
CREATE INDEX idx_observations_code ON observations(code);
CREATE INDEX idx_observations_date ON observations(date);
CREATE INDEX idx_rejects_file ON rejects(file);
"""


def load_generic_map() -> dict[str, str]:
    mapping: dict[str, str] = {}
    if GENERIC_MAP_PATH.exists():
        with open(GENERIC_MAP_PATH, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                mapping[row["rxcui"].strip()] = row["generic_name"].strip()
    return mapping


def _offset_for(salt: str, patient_id: str) -> int:
    """Deterministic per-patient date shift in days, in [-365, +365]."""
    rng = random.Random(f"{salt}:shift:{patient_id}")
    return rng.randint(-365, 365)


def _shift(day: date | None, offset: int) -> date | None:
    if day is None or offset == 0:
        return day
    shifted = day + timedelta(days=offset)
    if shifted < date(1900, 1, 1) or shifted > date(2100, 1, 1):
        return day
    return shifted


def _raw_hash(values: list[str]) -> bytes:
    return hashlib.md5("\x1f".join(values).encode("utf-8")).digest()


def _blank_counts(row: dict[str, str], counter: Counter) -> None:
    for key, value in row.items():
        if value is None or str(value).strip() == "":
            counter[key] += 1


def _latest_before(series: list[tuple[date, float]], day: date) -> float | None:
    """Latest value on or before ``day``; otherwise the earliest value."""
    if not series:
        return None
    before = [v for d, v in series if d <= day]
    if before:
        return before[-1]
    return series[0][1]


def ingest(
    data_dir: str,
    db_path: str,
    salt: str,
    shift_dates: bool = False,
    progress=None,
) -> dict:
    """Build the SQLite store from ``data_dir`` and return a stats dict."""
    data_dir = os.path.abspath(data_dir)
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")

    stats: dict = {
        "files": {},
        "reject_reasons": defaultdict(Counter),
        "blanks": defaultdict(Counter),
        "unit_conversions": defaultdict(Counter),
        "generic_conflicts": [],
        "shift_dates": shift_dates,
        "salt": salt,
    }

    generic_map = load_generic_map()

    def reject(file: str, row_number: int, reason: str, detail: str, raw: dict) -> None:
        stats["reject_reasons"][file][reason] += 1
        conn.execute(
            "INSERT INTO rejects(file, row_number, reason, detail, raw) VALUES (?,?,?,?,?)",
            (file, row_number, reason, detail, json.dumps(raw, ensure_ascii=False)),
        )

    # ------------------------------------------------------------------
    # patients.csv
    # ------------------------------------------------------------------
    patients_path = os.path.join(data_dir, "patients.csv")
    patients: dict[str, dict] = {}
    seen_patient_ids: set[str] = set()
    p_stats = Counter()
    with open(patients_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row_number, row in enumerate(reader, start=2):
            p_stats["rows"] += 1
            _blank_counts(row, stats["blanks"]["patients"])
            raw_id = (row.get("Id") or "").strip()
            if not raw_id:
                reject("patients", row_number, "missing_id", "Id is blank", row)
                continue
            if raw_id in seen_patient_ids:
                reject("patients", row_number, "duplicate_id", f"Id {raw_id} already seen", row)
                continue
            try:
                birth = parse_date(row.get("BIRTHDATE"))
            except ValueError:
                reject("patients", row_number, "invalid_birthdate", row.get("BIRTHDATE", ""), row)
                continue
            if birth is None:
                reject("patients", row_number, "missing_birthdate", "BIRTHDATE is blank", row)
                continue
            if birth > date.today():
                reject("patients", row_number, "future_birthdate", str(birth), row)
                continue
            death = None
            if (row.get("DEATHDATE") or "").strip():
                try:
                    death = parse_date(row.get("DEATHDATE"))
                except ValueError:
                    reject("patients", row_number, "invalid_deathdate", row.get("DEATHDATE", ""), row)
                    continue
                if death is not None and death < birth:
                    reject("patients", row_number, "death_before_birth", f"{death} < {birth}", row)
                    continue
            seen_patient_ids.add(raw_id)
            patient_id = stable_id(salt, "P", raw_id)
            offset = _offset_for(salt, patient_id) if shift_dates else 0
            patients[raw_id] = {
                "patient_id": patient_id,
                "birth": birth,
                "death": death,
                "gender": (row.get("GENDER") or "").strip() or None,
                "race": (row.get("RACE") or "").strip() or None,
                "ethnicity": (row.get("ETHNICITY") or "").strip() or None,
                "offset": offset,
            }
            conn.execute(
                "INSERT INTO patients(patient_id, birth_date, death_date, gender, race, ethnicity) VALUES (?,?,?,?,?,?)",
                (
                    patient_id,
                    str(_shift(birth, offset)),
                    str(_shift(death, offset)) if death else None,
                    patients[raw_id]["gender"],
                    patients[raw_id]["race"],
                    patients[raw_id]["ethnicity"],
                ),
            )
    p_stats["kept"] = len(patients)
    p_stats["rejected"] = p_stats["rows"] - p_stats["kept"]
    stats["files"]["patients"] = dict(p_stats)

    def patient_offset(raw_id: str) -> int:
        return patients[raw_id]["offset"] if raw_id in patients else 0

    # ------------------------------------------------------------------
    # conditions.csv
    # ------------------------------------------------------------------
    c_stats = Counter()
    with open(os.path.join(data_dir, "conditions.csv"), newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        batch = []
        seen: set[bytes] = set()
        for row_number, row in enumerate(reader, start=2):
            c_stats["rows"] += 1
            _blank_counts(row, stats["blanks"]["conditions"])
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                reject("conditions", row_number, "unknown_patient", raw_id, row)
                continue
            code = (row.get("CODE") or "").strip()
            if not code:
                reject("conditions", row_number, "missing_code", "CODE is blank", row)
                continue
            try:
                start = parse_date(row.get("START"))
            except ValueError:
                reject("conditions", row_number, "invalid_start_date", row.get("START", ""), row)
                continue
            if start is None:
                reject("conditions", row_number, "missing_start_date", "START is blank", row)
                continue
            stop = None
            if (row.get("STOP") or "").strip():
                try:
                    stop = parse_date(row.get("STOP"))
                except ValueError:
                    reject("conditions", row_number, "invalid_stop_date", row.get("STOP", ""), row)
                    continue
                if stop is not None and stop < start:
                    reject("conditions", row_number, "stop_before_start", f"{stop} < {start}", row)
                    continue
            h = _raw_hash(list(row.values()))
            if h in seen:
                reject("conditions", row_number, "duplicate", "exact duplicate of an earlier row", row)
                continue
            seen.add(h)
            offset = patient_offset(raw_id)
            raw_enc = (row.get("ENCOUNTER") or "").strip()
            batch.append(
                (
                    patients[raw_id]["patient_id"],
                    str(_shift(start, offset)),
                    str(_shift(stop, offset)) if stop else None,
                    code,
                    (row.get("DESCRIPTION") or "").strip() or None,
                    stable_id(salt, "E", raw_enc) if raw_enc else None,
                )
            )
            if len(batch) >= 10000:
                conn.executemany(
                    "INSERT INTO conditions(patient_id, start_date, stop_date, code, description, encounter_id) VALUES (?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()
        if batch:
            conn.executemany(
                "INSERT INTO conditions(patient_id, start_date, stop_date, code, description, encounter_id) VALUES (?,?,?,?,?,?)",
                batch,
            )
    c_stats["kept"] = c_stats["rows"] - sum(stats["reject_reasons"]["conditions"].values())
    c_stats["rejected"] = sum(stats["reject_reasons"]["conditions"].values())
    stats["files"]["conditions"] = dict(c_stats)

    # ------------------------------------------------------------------
    # medications.csv
    # ------------------------------------------------------------------
    m_stats = Counter()
    with open(os.path.join(data_dir, "medications.csv"), newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        batch = []
        seen = set()
        for row_number, row in enumerate(reader, start=2):
            m_stats["rows"] += 1
            _blank_counts(row, stats["blanks"]["medications"])
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                reject("medications", row_number, "unknown_patient", raw_id, row)
                continue
            code = (row.get("CODE") or "").strip()
            if not code:
                reject("medications", row_number, "missing_code", "CODE is blank", row)
                continue
            description = (row.get("DESCRIPTION") or "").strip()
            generic = generic_map.get(code)
            if not generic:
                generic = generic_from_description(description)
                if generic == "unknown":
                    reject("medications", row_number, "unknown_generic", f"code {code}", row)
                    continue
            try:
                start = parse_date(row.get("START"))
            except ValueError:
                reject("medications", row_number, "invalid_start_date", row.get("START", ""), row)
                continue
            if start is None:
                reject("medications", row_number, "missing_start_date", "START is blank", row)
                continue
            stop = None
            if (row.get("STOP") or "").strip():
                try:
                    stop = parse_date(row.get("STOP"))
                except ValueError:
                    reject("medications", row_number, "invalid_stop_date", row.get("STOP", ""), row)
                    continue
                if stop is not None and stop < start:
                    reject("medications", row_number, "stop_before_start", f"{stop} < {start}", row)
                    continue
            h = _raw_hash(list(row.values()))
            if h in seen:
                reject("medications", row_number, "duplicate", "exact duplicate of an earlier row", row)
                continue
            seen.add(h)
            offset = patient_offset(raw_id)
            raw_enc = (row.get("ENCOUNTER") or "").strip()
            raw_payer = (row.get("PAYER") or "").strip()
            batch.append(
                (
                    patients[raw_id]["patient_id"],
                    str(_shift(start, offset)),
                    str(_shift(stop, offset)) if stop else None,
                    code,
                    generic,
                    description or None,
                    stable_id(salt, "PAY", raw_payer) if raw_payer else None,
                    stable_id(salt, "E", raw_enc) if raw_enc else None,
                )
            )
            if len(batch) >= 10000:
                conn.executemany(
                    "INSERT INTO medications(patient_id, start_date, stop_date, code, generic, description, payer_id, encounter_id) VALUES (?,?,?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()
        if batch:
            conn.executemany(
                "INSERT INTO medications(patient_id, start_date, stop_date, code, generic, description, payer_id, encounter_id) VALUES (?,?,?,?,?,?,?,?)",
                batch,
            )
    m_stats["kept"] = m_stats["rows"] - sum(stats["reject_reasons"]["medications"].values())
    m_stats["rejected"] = sum(stats["reject_reasons"]["medications"].values())
    stats["files"]["medications"] = dict(m_stats)

    # Code/description conflicts: the RxNorm code is authoritative.  We record
    # the cases where the description does not contain the generic ingredient.
    conflicts: dict[str, dict] = {}
    with open(os.path.join(data_dir, "medications.csv"), newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = (row.get("CODE") or "").strip()
            if code in conflicts or code not in generic_map:
                continue
            generic = generic_map[code]
            first = generic.split(" / ")[0].strip().lower()
            desc = (row.get("DESCRIPTION") or "").lower()
            if first.split()[0] not in desc:
                conflicts[code] = {
                    "code": code,
                    "description": row.get("DESCRIPTION", ""),
                    "generic": generic,
                }
    stats["generic_conflicts"] = sorted(conflicts.values(), key=lambda x: x["code"])

    # ------------------------------------------------------------------
    # observations.csv: pass 1 collects units and height/weight series
    # ------------------------------------------------------------------
    obs_path = os.path.join(data_dir, "observations.csv")
    units_by_code: dict[str, Counter] = defaultdict(Counter)
    height_series: dict[str, list[tuple[date, float]]] = defaultdict(list)
    weight_series: dict[str, list[tuple[date, float]]] = defaultdict(list)
    with open(obs_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                continue
            code = (row.get("CODE") or "").strip()
            unit = (row.get("UNITS") or "").strip()
            if unit:
                units_by_code[code][unit] += 1
            if code in (HEIGHT_CODE, WEIGHT_CODE):
                try:
                    day = parse_date(row.get("DATE"))
                except ValueError:
                    continue
                value = safe_float(row.get("VALUE"))
                if day is None or value is None:
                    continue
                if code == HEIGHT_CODE:
                    height_series[raw_id].append((day, value))
                else:
                    weight_series[raw_id].append((day, value))
    for series in height_series.values():
        series.sort(key=lambda x: x[0])
    for series in weight_series.values():
        series.sort(key=lambda x: x[0])

    canonical_unit: dict[str, str] = {}
    for code, counter in units_by_code.items():
        canonical_unit[code] = counter.most_common(1)[0][0]

    # ------------------------------------------------------------------
    # observations.csv: pass 2 normalizes and writes
    # ------------------------------------------------------------------
    o_stats = Counter()
    with open(obs_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        batch = []
        seen = set()
        for row_number, row in enumerate(reader, start=2):
            o_stats["rows"] += 1
            _blank_counts(row, stats["blanks"]["observations"])
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                reject("observations", row_number, "unknown_patient", raw_id, row)
                continue
            code = (row.get("CODE") or "").strip()
            if not code:
                reject("observations", row_number, "missing_code", "CODE is blank", row)
                continue
            try:
                day = parse_date(row.get("DATE"))
            except ValueError:
                reject("observations", row_number, "invalid_date", row.get("DATE", ""), row)
                continue
            if day is None:
                reject("observations", row_number, "missing_date", "DATE is blank", row)
                continue
            h = _raw_hash(list(row.values()))
            if h in seen:
                reject("observations", row_number, "duplicate", "exact duplicate of an earlier row", row)
                continue
            seen.add(h)

            value_raw = (row.get("VALUE") or "").strip()
            unit = (row.get("UNITS") or "").strip()
            typ = (row.get("TYPE") or "").strip().lower()
            raw_enc = (row.get("ENCOUNTER") or "").strip()
            encounter_id = stable_id(salt, "E", raw_enc) if raw_enc else None
            value = safe_float(value_raw)
            if not typ:
                typ = "numeric" if value is not None else "text"

            if typ == "numeric":
                if value_raw == "":
                    reject("observations", row_number, "missing_value", "VALUE is blank", row)
                    continue
                if value is None:
                    reject("observations", row_number, "non_numeric_value", value_raw, row)
                    continue
                if value < 0 and code not in ("38265-5",):  # T-score can be negative
                    reject("observations", row_number, "negative_value", value_raw, row)
                    continue
                if not unit:
                    reject("observations", row_number, "missing_unit", "numeric value without unit", row)
                    continue
                canonical = canonical_unit.get(code, unit)
                converted = None
                method = None
                if code == A1C_CODE:
                    if unit == "%":
                        converted = value
                    elif unit == "mmol/mol":
                        converted = 0.09148 * value + 2.152
                        method = "NGSP = 0.09148 * IFCC + 2.152"
                    else:
                        reject("observations", row_number, "unit_not_normalizable", f"{code} {unit}", row)
                        continue
                    canonical = "%"
                elif code == "10834-0":
                    if unit == "g/L":
                        converted = value
                    elif unit == "g/dL":
                        converted = value * 10.0
                        method = "g/dL * 10 = g/L"
                    else:
                        reject("observations", row_number, "unit_not_normalizable", f"{code} {unit}", row)
                        continue
                    canonical = "g/L"
                elif code in ("6768-6", "1742-6", "1920-8"):
                    if unit in ("U/L", "[iU]/L"):
                        converted = value
                    else:
                        reject("observations", row_number, "unit_not_normalizable", f"{code} {unit}", row)
                        continue
                    canonical = "U/L"
                elif code == EGFR_CODE:
                    if unit == "mL/min/{1.73_m2}":
                        converted = value
                    elif unit == "mL/min":
                        height = _latest_before(height_series.get(raw_id, []), day)
                        weight = _latest_before(weight_series.get(raw_id, []), day)
                        if height is None or weight is None or height <= 0 or weight <= 0:
                            reject("observations", row_number, "egfr_no_bsa", "no height/weight for unit conversion", row)
                            continue
                        bsa = mosteller_bsa(height, weight)
                        converted = value * 1.73 / bsa
                        method = "Mosteller BSA: value * 1.73 / sqrt(height*weight/3600)"
                    else:
                        reject("observations", row_number, "unit_not_normalizable", f"{code} {unit}", row)
                        continue
                    canonical = "mL/min/{1.73_m2}"
                else:
                    if unit != canonical:
                        reject("observations", row_number, "unit_not_normalizable", f"{code} {unit} != {canonical}", row)
                        continue
                    converted = value
                if method:
                    stats["unit_conversions"][code][f"{unit}->{canonical} ({method})"] += 1
                offset = patient_offset(raw_id)
                batch.append(
                    (
                        patients[raw_id]["patient_id"],
                        str(_shift(day, offset)),
                        code,
                        (row.get("DESCRIPTION") or "").strip() or None,
                        converted,
                        None,
                        canonical,
                        "numeric",
                        encounter_id,
                    )
                )
            else:
                offset = patient_offset(raw_id)
                batch.append(
                    (
                        patients[raw_id]["patient_id"],
                        str(_shift(day, offset)),
                        code,
                        (row.get("DESCRIPTION") or "").strip() or None,
                        None,
                        value_raw,
                        unit or None,
                        "text",
                        encounter_id,
                    )
                )
            if len(batch) >= 10000:
                conn.executemany(
                    "INSERT INTO observations(patient_id, date, code, description, value, value_text, unit, type, encounter_id) VALUES (?,?,?,?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()
        if batch:
            conn.executemany(
                "INSERT INTO observations(patient_id, date, code, description, value, value_text, unit, type, encounter_id) VALUES (?,?,?,?,?,?,?,?,?)",
                batch,
            )
    o_stats["kept"] = o_stats["rows"] - sum(stats["reject_reasons"]["observations"].values())
    o_stats["rejected"] = sum(stats["reject_reasons"]["observations"].values())
    stats["files"]["observations"] = dict(o_stats)

    conn.executescript(INDEXES)
    conn.commit()

    # Meta
    conn.execute("INSERT INTO meta(key, value) VALUES (?,?)", ("salt", salt))
    conn.execute("INSERT INTO meta(key, value) VALUES (?,?)", ("shift_dates", "1" if shift_dates else "0"))
    conn.commit()
    conn.close()

    # Convert defaultdicts to plain dicts for JSON output
    stats["reject_reasons"] = {k: dict(v) for k, v in stats["reject_reasons"].items()}
    stats["blanks"] = {k: dict(v) for k, v in stats["blanks"].items()}
    stats["unit_conversions"] = {k: dict(v) for k, v in stats["unit_conversions"].items()}
    stats["canonical_units"] = canonical_unit
    return stats
