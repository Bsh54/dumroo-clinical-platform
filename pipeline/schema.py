"""SQLite schema for the normalized clinical store."""

from __future__ import annotations

import sqlite3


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


def create_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.executescript(INDEXES)
