"""직원 마스터 데이터(200명) 시드 스크립트.

- 관리직 62명: config.MANAGEMENT_DEPARTMENTS 정원대로 부서 배정, 이름은 CELEBRITY_NAMES 표본 사용
- 현장직 138명: 이름은 HISTORICAL_FIGURES 표본 사용
- 이름 풀이 필요 인원보다 적을 경우 순환 재사용하되, 중복 시 "(2)"처럼 순번을 붙여 구분

실행: python seed_employees.py [--reset]
"""
from __future__ import annotations

import argparse
import itertools
import random
from datetime import date

from config import (
    CATEGORY_FIELD,
    CATEGORY_MANAGEMENT,
    FIELD_DEPARTMENT_NAME,
    FIELD_HEADCOUNT,
    MANAGEMENT_DEPARTMENTS,
    MANAGEMENT_HEADCOUNT,
)
from db import get_connection, init_db
from names import CELEBRITY_NAMES, HISTORICAL_FIGURES

SEED_RANDOM = random.Random(2026)  # 재현 가능한 시드 데이터를 위한 고정 시드


def _name_stream(pool: list[str]) -> itertools.count:
    """이름 풀을 셔플 후 무한 반복하며, 재사용 시 (n) 접미사를 붙여 반환."""
    unique_pool = list(dict.fromkeys(pool))  # 순서 보존 중복 제거
    SEED_RANDOM.shuffle(unique_pool)
    counts: dict[str, int] = {}
    for name in itertools.cycle(unique_pool):
        counts[name] = counts.get(name, 0) + 1
        seq = counts[name]
        yield name if seq == 1 else f"{name}({seq})"


def build_employees() -> list[tuple]:
    rows: list[tuple] = []
    hire_base = date(2020, 1, 1)

    # 관리직: 부서별 정원대로 배정
    mgmt_names = _name_stream(CELEBRITY_NAMES)
    mgmt_seq = 1
    for dept, headcount in MANAGEMENT_DEPARTMENTS.items():
        for _ in range(headcount):
            emp_id = f"M-{dept}-{mgmt_seq:03d}"
            name = next(mgmt_names)
            hire_date = hire_base.replace(
                year=hire_base.year + SEED_RANDOM.randint(0, 5)
            )
            rows.append((emp_id, name, CATEGORY_MANAGEMENT, dept, hire_date.isoformat(), 1))
            mgmt_seq += 1
    assert mgmt_seq - 1 == MANAGEMENT_HEADCOUNT

    # 현장직: 단일 부서(현장직)로 배정
    field_names = _name_stream(HISTORICAL_FIGURES)
    for i in range(1, FIELD_HEADCOUNT + 1):
        emp_id = f"F-{i:03d}"
        name = next(field_names)
        hire_date = hire_base.replace(year=hire_base.year + SEED_RANDOM.randint(0, 5))
        rows.append((emp_id, name, CATEGORY_FIELD, FIELD_DEPARTMENT_NAME, hire_date.isoformat(), 1))

    return rows


def seed(reset: bool = False) -> None:
    init_db()
    conn = get_connection()
    try:
        if reset:
            conn.execute("DELETE FROM attendance")
            conn.execute("DELETE FROM employees")
        rows = build_employees()
        conn.executemany(
            """INSERT OR IGNORE INTO employees
               (emp_id, name, category, department, hire_date, active)
               VALUES (?, ?, ?, ?, ?, ?)""",
            rows,
        )
        conn.commit()
        total = conn.execute("SELECT COUNT(*) FROM employees").fetchone()[0]
        print(f"시드 완료: employees 테이블 총 {total}명 (신규 삽입 {len(rows)}건 시도)")
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="200명 직원 마스터 데이터 시드")
    parser.add_argument("--reset", action="store_true", help="기존 직원/근태 데이터를 모두 삭제 후 재생성")
    args = parser.parse_args()
    seed(reset=args.reset)
