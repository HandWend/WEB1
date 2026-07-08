"""SQLite 저장소 초기화 및 연결 헬퍼."""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "attendance.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    emp_id      TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,      -- '현장직' | '관리직'
    department  TEXT NOT NULL,
    hire_date   TEXT,
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS attendance (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    emp_id             TEXT NOT NULL,
    work_date          TEXT NOT NULL,          -- YYYY-MM-DD
    check_in           TEXT,                   -- HH:MM:SS
    check_out          TEXT,                   -- HH:MM:SS
    status_code        TEXT,                   -- 14개 근태코드 또는 NULL
    auto_flag          INTEGER NOT NULL DEFAULT 0,
    overtime_minutes   INTEGER NOT NULL DEFAULT 0,
    allowance_hours    REAL NOT NULL DEFAULT 0,
    note               TEXT DEFAULT '',
    UNIQUE(emp_id, work_date),
    FOREIGN KEY (emp_id) REFERENCES employees(emp_id)
);

CREATE TABLE IF NOT EXISTS holidays (
    holiday_date TEXT PRIMARY KEY,
    name         TEXT
);

CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(work_date);
CREATE INDEX IF NOT EXISTS idx_attendance_emp ON attendance(emp_id);
"""


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print(f"DB 초기화 완료: {DB_PATH}")
