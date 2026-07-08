"""시간 기반 근태 자동 판정 엔진.

- 표준 출근시각(08:30) 경과 후 체크인 -> 자동 '지각' 표기
- 근무일 마감시각(DAY_FINALIZE_TIME)까지 체크인/휴가코드가 전혀 없으면 -> 자동 '결근' 확정
- 현장직: 18:30 이후 퇴근 시 초과근무(분) 자동 집계 (2026-08-01 시행분부터)
- 관리직: 토요일/공휴일 근무 시 실근무시간을 수당대상 시간으로 자동 집계
- AttendanceScheduler: 위 판정을 주기적으로 백그라운드에서 재실행하여
  보고 양식이 시간 경과에 따라 실시간으로 갱신되도록 한다.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime
from datetime import time as dtime
from typing import Optional

from config import (
    CATEGORY_FIELD,
    CATEGORY_MANAGEMENT,
    DAY_FINALIZE_TIME,
    FIELD_OT_EFFECTIVE_DATE,
    FIELD_OT_START_TIME,
    LEAVE_CODES,
    STANDARD_START,
)
from db import get_connection


def _parse_time(value: Optional[str]) -> Optional[dtime]:
    if not value:
        return None
    return datetime.strptime(value, "%H:%M:%S").time()


def is_holiday(conn: sqlite3.Connection, d: date) -> bool:
    row = conn.execute(
        "SELECT 1 FROM holidays WHERE holiday_date=?", (d.isoformat(),)
    ).fetchone()
    return row is not None


def employee_exists(emp_id: str) -> bool:
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT 1 FROM employees WHERE emp_id=? AND active=1", (emp_id,)
        ).fetchone()
        return row is not None
    finally:
        conn.close()


def get_or_create_record(conn: sqlite3.Connection, emp_id: str, work_date: date) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM attendance WHERE emp_id=? AND work_date=?",
        (emp_id, work_date.isoformat()),
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO attendance (emp_id, work_date) VALUES (?, ?)",
            (emp_id, work_date.isoformat()),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM attendance WHERE emp_id=? AND work_date=?",
            (emp_id, work_date.isoformat()),
        ).fetchone()
    return row


def record_check_in(emp_id: str, work_date: date, check_in_time: dtime) -> None:
    conn = get_connection()
    try:
        get_or_create_record(conn, emp_id, work_date)
        conn.execute(
            "UPDATE attendance SET check_in=? WHERE emp_id=? AND work_date=?",
            (check_in_time.strftime("%H:%M:%S"), emp_id, work_date.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()


def record_check_out(emp_id: str, work_date: date, check_out_time: dtime) -> None:
    conn = get_connection()
    try:
        get_or_create_record(conn, emp_id, work_date)
        conn.execute(
            "UPDATE attendance SET check_out=? WHERE emp_id=? AND work_date=?",
            (check_out_time.strftime("%H:%M:%S"), emp_id, work_date.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()


def set_status_code(emp_id: str, work_date: date, status_code: str, note: str = "") -> None:
    """수동(승인) 근태코드 지정 — 연차/경조/교육 등 사람이 입력하는 코드."""
    conn = get_connection()
    try:
        get_or_create_record(conn, emp_id, work_date)
        conn.execute(
            "UPDATE attendance SET status_code=?, auto_flag=0, note=? "
            "WHERE emp_id=? AND work_date=?",
            (status_code, note, emp_id, work_date.isoformat()),
        )
        conn.commit()
    finally:
        conn.close()


def compute_field_overtime_minutes(work_date: date, check_out: dtime) -> int:
    if work_date < FIELD_OT_EFFECTIVE_DATE:
        return 0
    if check_out <= FIELD_OT_START_TIME:
        return 0
    base = datetime.combine(work_date, FIELD_OT_START_TIME)
    end = datetime.combine(work_date, check_out)
    return int((end - base).total_seconds() // 60)


def compute_management_allowance_hours(
    conn: sqlite3.Connection, work_date: date, check_in: dtime, check_out: dtime
) -> float:
    is_saturday = work_date.weekday() == 5
    if not (is_saturday or is_holiday(conn, work_date)):
        return 0.0
    start_dt = datetime.combine(work_date, check_in)
    end_dt = datetime.combine(work_date, check_out)
    worked_hours = (end_dt - start_dt).total_seconds() / 3600
    worked_hours = max(0.0, worked_hours - 1.0)  # 휴게 1시간 차감 (표준 근무시간 산정과 동일 기준)
    return round(worked_hours, 2)


def evaluate_employee(conn: sqlite3.Connection, emp: sqlite3.Row, now: datetime) -> None:
    work_date = now.date()
    record = get_or_create_record(conn, emp["emp_id"], work_date)

    # 사람이 수동으로 입력한 휴가/인사성 코드는 자동판정이 덮어쓰지 않는다.
    manual_leave = bool(record["status_code"]) and record["status_code"] in LEAVE_CODES and not record["auto_flag"]

    if not manual_leave:
        check_in = _parse_time(record["check_in"])
        if check_in is not None:
            new_status = "지각" if check_in > STANDARD_START else "정상"
            conn.execute(
                "UPDATE attendance SET status_code=?, auto_flag=1 WHERE id=?",
                (new_status, record["id"]),
            )
        elif now.time() >= DAY_FINALIZE_TIME:
            conn.execute(
                "UPDATE attendance SET status_code='결근', auto_flag=1 WHERE id=?",
                (record["id"],),
            )
        # 마감 이전 & 체크인 없음 -> 상태코드 비움(리포트 레이어에서 '출근전/미확인'으로 표시)
        else:
            conn.execute(
                "UPDATE attendance SET status_code=NULL, auto_flag=1 WHERE id=? AND auto_flag=1",
                (record["id"],),
            )

    record = conn.execute("SELECT * FROM attendance WHERE id=?", (record["id"],)).fetchone()
    check_out = _parse_time(record["check_out"])

    if emp["category"] == CATEGORY_FIELD and check_out is not None:
        ot_minutes = compute_field_overtime_minutes(work_date, check_out)
        conn.execute(
            "UPDATE attendance SET overtime_minutes=? WHERE id=?", (ot_minutes, record["id"])
        )

    if emp["category"] == CATEGORY_MANAGEMENT and check_out is not None:
        check_in = _parse_time(record["check_in"])
        if check_in is not None:
            allowance = compute_management_allowance_hours(conn, work_date, check_in, check_out)
            conn.execute(
                "UPDATE attendance SET allowance_hours=? WHERE id=?", (allowance, record["id"])
            )


def run_auto_update(now: Optional[datetime] = None) -> int:
    """전 직원에 대해 시간 기반 근태 자동판정을 1회 실행한다."""
    now = now or datetime.now()
    conn = get_connection()
    try:
        employees = conn.execute("SELECT * FROM employees WHERE active=1").fetchall()
        for emp in employees:
            evaluate_employee(conn, emp, now)
        conn.commit()
        return len(employees)
    finally:
        conn.close()


class AttendanceScheduler:
    """근태 자동판정을 주기적으로 백그라운드에서 재실행하는 스케줄러.

    Flask 앱 기동 시 start() 를 호출하면 interval_seconds 마다
    run_auto_update() 가 실행되어 보고 양식이 실시간으로 갱신된다.
    """

    def __init__(self, interval_seconds: int = 30):
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                run_auto_update()
            except Exception as exc:  # pragma: no cover - 운영 중 예외 로깅용
                print(f"[AttendanceScheduler] 자동갱신 오류: {exc}")
            self._stop_event.wait(self.interval_seconds)
