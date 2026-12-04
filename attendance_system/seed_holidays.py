"""holidays 테이블에 표본 공휴일 데이터를 채워 넣는다.

실행: python seed_holidays.py
"""
from __future__ import annotations

from db import get_connection, init_db
from holidays_sample import FIXED_HOLIDAYS_2026


def seed() -> None:
    init_db()
    conn = get_connection()
    try:
        conn.executemany(
            "INSERT OR IGNORE INTO holidays (holiday_date, name) VALUES (?, ?)",
            FIXED_HOLIDAYS_2026,
        )
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM holidays").fetchone()[0]
        print(f"공휴일 시드 완료: holidays 테이블 총 {total}건")
    finally:
        conn.close()


if __name__ == "__main__":
    seed()
