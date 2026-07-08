"""근태 자동화 프로그램 데이터 모델."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from typing import Optional


@dataclass
class Employee:
    emp_id: str
    name: str
    category: str          # '현장직' | '관리직'
    department: str
    hire_date: date
    active: bool = True


@dataclass
class AttendanceRecord:
    emp_id: str
    work_date: date
    check_in: Optional[time] = None
    check_out: Optional[time] = None
    status_code: Optional[str] = None     # 14개 근태코드 중 하나, 없으면 정상/미확인
    auto_flag: bool = False               # 시스템이 자동 판정한 값이면 True
    overtime_minutes: int = 0             # 현장직 초과근무(분)
    allowance_hours: float = 0.0          # 관리직 토요/공휴 수당 대상 시간
    note: str = ""
