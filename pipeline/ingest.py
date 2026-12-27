"""Ingest the four CSV files into one SQLite store."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import sqlite3
from collections import Counter, defaultdict
from datetime import date, timedelta

from .config import HEIGHT_CODE, NEGATIVE_OK_CODES, WEIGHT_CODE
from .normalize import UnitError, canonical_units, convert_value, load_generic_map
from .schema import create_schema
from .util import generic_from_description, parse_date, safe_float, stable_id


def _offset_for(salt: str, patient_id: str) -> int:
    return random.Random(f"{salt}:shift:{patient_id}").randint(-365, 365)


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


def _reader_with_index(fh, columns: list[str]):
    reader = csv.reader(fh)
    header = next(reader)
    index = {name: header.index(name) if name in header else None for name in columns}
    return reader, header, index


def _cell(row: list[str], index: dict[str, int | None], name: str) -> str:
    position = index.get(name)
    return row[position] if position is not None and position < len(row) else ""


def _blank_counts_list(row: list[str], header: list[str], counter: Counter) -> None:
    for position, value in enumerate(row):
        if (value is None or value.strip() == "") and position < len(header):
            counter[header[position]] += 1


def _latest_before(series: list[tuple[date, float]], day: date) -> float | None:
    if not series:
        return None
    before = [value for d, value in series if d <= day]
    return before[-1] if before else series[0][1]


def _cached_id(salt: str, prefix: str, raw: str, cache: dict[str, str]) -> str | None:
    if not raw:
        return None
    value = cache.get(raw)
    if value is None:
        value = stable_id(salt, prefix, raw)
        cache[raw] = value
    return value


class RejectLog:
    def __init__(self, conn: sqlite3.Connection, stats: dict):
        self.conn = conn
        self.stats = stats

    def add(self, file: str, row_number: int, reason: str, detail: str, raw: dict) -> None:
        self.stats["reject_reasons"][file][reason] += 1
        self.conn.execute(
            "INSERT INTO rejects(file, row_number, reason, detail, raw) VALUES (?,?,?,?,?)",
            (file, row_number, reason, detail, json.dumps(raw, ensure_ascii=False)),
        )


def _ingest_patients(conn, data_dir, salt, shift_dates, stats, reject) -> dict[str, dict]:
    patients: dict[str, dict] = {}
    seen: set[str] = set()
    counts = Counter()
    path = os.path.join(data_dir, "patients.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        for row_number, row in enumerate(csv.DictReader(fh), start=2):
            counts["rows"] += 1
            _blank_counts(row, stats["blanks"]["patients"])
            raw_id = (row.get("Id") or "").strip()
            if not raw_id:
                reject.add("patients", row_number, "missing_id", "Id is blank", row)
                continue
            if raw_id in seen:
                reject.add("patients", row_number, "duplicate_id", f"Id {raw_id} already seen", row)
                continue
            try:
                birth = parse_date(row.get("BIRTHDATE"))
            except ValueError:
                reject.add("patients", row_number, "invalid_birthdate", row.get("BIRTHDATE", ""), row)
                continue
            if birth is None:
                reject.add("patients", row_number, "missing_birthdate", "BIRTHDATE is blank", row)
                continue
            if birth > date.today():
                reject.add("patients", row_number, "future_birthdate", str(birth), row)
                continue
            death = None
            if (row.get("DEATHDATE") or "").strip():
                try:
                    death = parse_date(row.get("DEATHDATE"))
                except ValueError:
                    reject.add("patients", row_number, "invalid_deathdate", row.get("DEATHDATE", ""), row)
                    continue
                if death is not None and death < birth:
                    reject.add("patients", row_number, "death_before_birth", f"{death} < {birth}", row)
                    continue
            seen.add(raw_id)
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
    counts["kept"] = len(patients)
    counts["rejected"] = counts["rows"] - counts["kept"]
    stats["files"]["patients"] = dict(counts)
    return patients


def _ingest_conditions(conn, data_dir, patients, salt, stats, reject, encounter_cache) -> None:
    counts = Counter()
    path = os.path.join(data_dir, "conditions.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        batch = []
        seen: set[bytes] = set()
        for row_number, row in enumerate(csv.DictReader(fh), start=2):
            counts["rows"] += 1
            _blank_counts(row, stats["blanks"]["conditions"])
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                reject.add("conditions", row_number, "unknown_patient", raw_id, row)
                continue
            code = (row.get("CODE") or "").strip()
            if not code:
                reject.add("conditions", row_number, "missing_code", "CODE is blank", row)
                continue
            try:
                start = parse_date(row.get("START"))
            except ValueError:
                reject.add("conditions", row_number, "invalid_start_date", row.get("START", ""), row)
                continue
            if start is None:
                reject.add("conditions", row_number, "missing_start_date", "START is blank", row)
                continue
            stop = None
            if (row.get("STOP") or "").strip():
                try:
                    stop = parse_date(row.get("STOP"))
                except ValueError:
                    reject.add("conditions", row_number, "invalid_stop_date", row.get("STOP", ""), row)
                    continue
                if stop is not None and stop < start:
                    reject.add("conditions", row_number, "stop_before_start", f"{stop} < {start}", row)
                    continue
            digest = _raw_hash(list(row.values()))
            if digest in seen:
                reject.add("conditions", row_number, "duplicate", "exact duplicate of an earlier row", row)
                continue
            seen.add(digest)
            offset = patients[raw_id]["offset"]
            raw_enc = (row.get("ENCOUNTER") or "").strip()
            batch.append(
                (
                    patients[raw_id]["patient_id"],
                    str(_shift(start, offset)),
                    str(_shift(stop, offset)) if stop else None,
                    code,
                    (row.get("DESCRIPTION") or "").strip() or None,
                    _cached_id(salt, "E", raw_enc, encounter_cache),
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
    counts["kept"] = counts["rows"] - sum(stats["reject_reasons"]["conditions"].values())
    counts["rejected"] = sum(stats["reject_reasons"]["conditions"].values())
    stats["files"]["conditions"] = dict(counts)


def _ingest_medications(conn, data_dir, patients, salt, stats, reject, generic_map, encounter_cache, payer_cache) -> None:
    counts = Counter()
    path = os.path.join(data_dir, "medications.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        batch = []
        seen: set[bytes] = set()
        for row_number, row in enumerate(csv.DictReader(fh), start=2):
            counts["rows"] += 1
            _blank_counts(row, stats["blanks"]["medications"])
            raw_id = (row.get("PATIENT") or "").strip()
            if raw_id not in patients:
                reject.add("medications", row_number, "unknown_patient", raw_id, row)
                continue
            code = (row.get("CODE") or "").strip()
            if not code:
                reject.add("medications", row_number, "missing_code", "CODE is blank", row)
                continue
            description = (row.get("DESCRIPTION") or "").strip()
            generic = generic_map.get(code) or generic_from_description(description)
            if generic == "unknown":
                reject.add("medications", row_number, "unknown_generic", f"code {code}", row)
                continue
            try:
                start = parse_date(row.get("START"))
            except ValueError:
                reject.add("medications", row_number, "invalid_start_date", row.get("START", ""), row)
                continue
            if start is None:
                reject.add("medications", row_number, "missing_start_date", "START is blank", row)
                continue
            stop = None
            if (row.get("STOP") or "").strip():
                try:
                    stop = parse_date(row.get("STOP"))
                except ValueError:
                    reject.add("medications", row_number, "invalid_stop_date", row.get("STOP", ""), row)
                    continue
                if stop is not None and stop < start:
                    reject.add("medications", row_number, "stop_before_start", f"{stop} < {start}", row)
                    continue
            digest = _raw_hash(list(row.values()))
            if digest in seen:
                reject.add("medications", row_number, "duplicate", "exact duplicate of an earlier row", row)
                continue
            seen.add(digest)
            offset = patients[raw_id]["offset"]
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
                    _cached_id(salt, "PAY", raw_payer, payer_cache),
                    _cached_id(salt, "E", raw_enc, encounter_cache),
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
    counts["kept"] = counts["rows"] - sum(stats["reject_reasons"]["medications"].values())
    counts["rejected"] = sum(stats["reject_reasons"]["medications"].values())
    stats["files"]["medications"] = dict(counts)


def _scan_observations(data_dir, patients):
    units_by_code: dict[str, Counter] = defaultdict(Counter)
    height_series: dict[str, list[tuple[date, float]]] = defaultdict(list)
    weight_series: dict[str, list[tuple[date, float]]] = defaultdict(list)
    path = os.path.join(data_dir, "observations.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader, header, index = _reader_with_index(fh, ["PATIENT", "CODE", "UNITS", "DATE", "VALUE"])
        for row in reader:
            raw_id = _cell(row, index, "PATIENT").strip()
            if raw_id not in patients:
                continue
            code = _cell(row, index, "CODE").strip()
            unit = _cell(row, index, "UNITS").strip()
            if unit:
                units_by_code[code][unit] += 1
            if code in (HEIGHT_CODE, WEIGHT_CODE):
                try:
                    day = parse_date(_cell(row, index, "DATE"))
                except ValueError:
                    continue
                value = safe_float(_cell(row, index, "VALUE"))
                if day is None or value is None:
                    continue
                target = height_series if code == HEIGHT_CODE else weight_series
                target[raw_id].append((day, value))
    for series in height_series.values():
        series.sort(key=lambda item: item[0])
    for series in weight_series.values():
        series.sort(key=lambda item: item[0])
    return units_by_code, height_series, weight_series


def _ingest_observations(
    conn, data_dir, patients, salt, stats, reject, units_by_code, height_series, weight_series, encounter_cache
) -> None:
    canonical = canonical_units(units_by_code)
    counts = Counter()
    path = os.path.join(data_dir, "observations.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        reader, header, index = _reader_with_index(
            fh, ["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"]
        )
        batch = []
        seen: set[bytes] = set()
        for row_number, row in enumerate(reader, start=2):
            counts["rows"] += 1
            _blank_counts_list(row, header, stats["blanks"]["observations"])
            raw_id = _cell(row, index, "PATIENT").strip()
            if raw_id not in patients:
                reject.add("observations", row_number, "unknown_patient", raw_id, dict(zip(header, row)))
                continue
            code = _cell(row, index, "CODE").strip()
            if not code:
                reject.add("observations", row_number, "missing_code", "CODE is blank", dict(zip(header, row)))
                continue
            try:
                day = parse_date(_cell(row, index, "DATE"))
            except ValueError:
                reject.add("observations", row_number, "invalid_date", _cell(row, index, "DATE"), dict(zip(header, row)))
                continue
            if day is None:
                reject.add("observations", row_number, "missing_date", "DATE is blank", dict(zip(header, row)))
                continue
            digest = _raw_hash(row)
            if digest in seen:
                reject.add("observations", row_number, "duplicate", "exact duplicate of an earlier row", dict(zip(header, row)))
                continue
            seen.add(digest)

            value_raw = _cell(row, index, "VALUE").strip()
            unit = _cell(row, index, "UNITS").strip()
            typ = _cell(row, index, "TYPE").strip().lower()
            raw_enc = _cell(row, index, "ENCOUNTER").strip()
            encounter_id = _cached_id(salt, "E", raw_enc, encounter_cache)
            value = safe_float(value_raw)
            if not typ:
                typ = "numeric" if value is not None else "text"

            if typ == "numeric":
                if value_raw == "":
                    reject.add("observations", row_number, "missing_value", "VALUE is blank", dict(zip(header, row)))
                    continue
                if value is None:
                    reject.add("observations", row_number, "non_numeric_value", value_raw, dict(zip(header, row)))
                    continue
                if value < 0 and code not in NEGATIVE_OK_CODES:
                    reject.add("observations", row_number, "negative_value", value_raw, dict(zip(header, row)))
                    continue
                if not unit:
                    reject.add("observations", row_number, "missing_unit", "numeric value without unit", dict(zip(header, row)))
                    continue
                height = _latest_before(height_series.get(raw_id, []), day)
                weight = _latest_before(weight_series.get(raw_id, []), day)
                try:
                    converted, unit_out, method = convert_value(
                        code, value, unit, canonical.get(code, unit), height, weight
                    )
                except UnitError as exc:
                    reject.add("observations", row_number, exc.reason, exc.detail, dict(zip(header, row)))
                    continue
                if method:
                    stats["unit_conversions"][code][f"{unit}->{unit_out} ({method})"] += 1
                offset = patients[raw_id]["offset"]
                batch.append(
                    (
                        patients[raw_id]["patient_id"],
                        str(_shift(day, offset)),
                        code,
                        _cell(row, index, "DESCRIPTION").strip() or None,
                        converted,
                        None,
                        unit_out,
                        "numeric",
                        encounter_id,
                    )
                )
            else:
                offset = patients[raw_id]["offset"]
                batch.append(
                    (
                        patients[raw_id]["patient_id"],
                        str(_shift(day, offset)),
                        code,
                        _cell(row, index, "DESCRIPTION").strip() or None,
                        None,
                        value_raw,
                        unit or None,
                        "text",
                        encounter_id,
                    )
                )
            if len(batch) >= 50000:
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
    counts["kept"] = counts["rows"] - sum(stats["reject_reasons"]["observations"].values())
    counts["rejected"] = sum(stats["reject_reasons"]["observations"].values())
    stats["files"]["observations"] = dict(counts)


def _generic_conflicts(data_dir, generic_map) -> list[dict]:
    conflicts: dict[str, dict] = {}
    path = os.path.join(data_dir, "medications.csv")
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            code = (row.get("CODE") or "").strip()
            if code in conflicts or code not in generic_map:
                continue
            generic = generic_map[code]
            first = generic.split(" / ")[0].strip().lower()
            if first.split()[0] not in (row.get("DESCRIPTION") or "").lower():
                conflicts[code] = {
                    "code": code,
                    "description": row.get("DESCRIPTION", ""),
                    "generic": generic,
                }
    return sorted(conflicts.values(), key=lambda item: item["code"])


def ingest(
    data_dir: str,
    db_path: str,
    salt: str,
    shift_dates: bool = False,
) -> dict:
    """Build the SQLite store from ``data_dir`` and return a stats dict."""
    data_dir = os.path.abspath(data_dir)
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    create_schema(conn)

    stats: dict = {
        "files": {},
        "reject_reasons": defaultdict(Counter),
        "blanks": defaultdict(Counter),
        "unit_conversions": defaultdict(Counter),
        "generic_conflicts": [],
        "shift_dates": shift_dates,
        "salt": salt,
    }
    reject = RejectLog(conn, stats)
    generic_map = load_generic_map()

    patients = _ingest_patients(conn, data_dir, salt, shift_dates, stats, reject)
    encounter_cache: dict[str, str] = {}
    payer_cache: dict[str, str] = {}
    _ingest_conditions(conn, data_dir, patients, salt, stats, reject, encounter_cache)
    _ingest_medications(conn, data_dir, patients, salt, stats, reject, generic_map, encounter_cache, payer_cache)
    units_by_code, height_series, weight_series = _scan_observations(data_dir, patients)
    _ingest_observations(
        conn, data_dir, patients, salt, stats, reject, units_by_code, height_series, weight_series, encounter_cache
    )
    stats["generic_conflicts"] = _generic_conflicts(data_dir, generic_map)
    stats["canonical_units"] = canonical_units(units_by_code)

    conn.execute("INSERT INTO meta(key, value) VALUES (?,?)", ("salt", salt))
    conn.execute("INSERT INTO meta(key, value) VALUES (?,?)", ("shift_dates", "1" if shift_dates else "0"))
    conn.commit()
    conn.close()

    stats["reject_reasons"] = {key: dict(value) for key, value in stats["reject_reasons"].items()}
    stats["blanks"] = {key: dict(value) for key, value in stats["blanks"].items()}
    stats["unit_conversions"] = {key: dict(value) for key, value in stats["unit_conversions"].items()}
    return stats
