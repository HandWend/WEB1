"""보고 양식(출근 보고 / 전일 근태 보고) 데이터 조립."""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta
from typing import Optional

from config import ATTENDANCE_CODES, AUX_STATUS_COLORS, STANDARD_START
from db import get_connection


def get_status_color(status: Optional[str]) -> str:
    if status in ATTENDANCE_CODES:
        return ATTENDANCE_CODES[status]["color"]
    if status in AUX_STATUS_COLORS:
        return AUX_STATUS_COLORS[status]
    return AUX_STATUS_COLORS["미확인"]


def _fetch_rows(work_date: date):
    conn = get_connection()
    try:
        return conn.execute(
            """
            SELECT e.emp_id, e.name, e.category, e.department,
                   a.check_in, a.check_out, a.status_code, a.auto_flag,
                   a.overtime_minutes, a.allowance_hours
            FROM employees e
            LEFT JOIN attendance a
                   ON a.emp_id = e.emp_id AND a.work_date = ?
            WHERE e.active = 1
            ORDER BY e.category DESC, e.department, e.emp_id
            """,
            (work_date.isoformat(),),
        ).fetchall()
    finally:
        conn.close()


def build_checkin_report(now: Optional[datetime] = None) -> dict:
    """당일 실시간 출근 보고용 양식 데이터."""
    now = now or datetime.now()
    work_date = now.date()
    rows = _fetch_rows(work_date)

    people = []
    status_counter: Counter = Counter()
    for r in rows:
        status = r["status_code"]
        if status is None:
            status = "출근전" if now.time() < STANDARD_START else "미확인"
        people.append(
            {
                "emp_id": r["emp_id"],
                "name": r["name"],
                "category": r["category"],
                "department": r["department"],
                "check_in": r["check_in"] or "-",
                "status": status,
                "color": get_status_color(status),
                "auto": bool(r["auto_flag"]),
            }
        )
        status_counter[status] += 1

    return {
        "work_date": work_date.isoformat(),
        "generated_at": now.strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(people),
        "people": people,
        "summary": sorted(status_counter.items(), key=lambda kv: -kv[1]),
        "legend": {**ATTENDANCE_CODES, **{k: {"color": v, "desc": k} for k, v in AUX_STATUS_COLORS.items()}},
    }


def fetch_still_clocked_in(work_date: date) -> list[dict]:
    """해당 날짜에 체크인은 했지만 아직 체크아웃하지 않은 인원 (자정 기준 잔업/야간근무 추정)."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT e.emp_id, e.name, e.category, e.department, a.check_in, a.status_code
            FROM attendance a
            JOIN employees e ON e.emp_id = a.emp_id
            WHERE a.work_date = ? AND a.check_in IS NOT NULL AND a.check_out IS NULL
            ORDER BY e.category DESC, e.department, e.emp_id
            """,
            (work_date.isoformat(),),
        ).fetchall()
    finally:
        conn.close()
    return [
        {
            "emp_id": r["emp_id"],
            "name": r["name"],
            "category": r["category"],
            "department": r["department"],
            "check_in": r["check_in"] or "-",
            "status": r["status_code"] or "야간근무",
            "color": get_status_color(r["status_code"] or "야간근무"),
        }
        for r in rows
    ]


def build_daily_report(target_date: Optional[date] = None) -> dict:
    """전일(또는 지정일) 근무인원 근태 보고용 양식 데이터."""
    target_date = target_date or (date.today() - timedelta(days=1))
    rows = _fetch_rows(target_date)

    people = []
    status_counter: Counter = Counter()
    total_field_ot_minutes = 0
    total_mgmt_allowance_hours = 0.0
    dept_summary: dict[str, Counter] = {}

    for r in rows:
        status = r["status_code"] or "미확인"
        color = get_status_color(status)
        ot_minutes = r["overtime_minutes"] or 0
        allowance = r["allowance_hours"] or 0.0
        people.append(
            {
                "emp_id": r["emp_id"],
                "name": r["name"],
                "category": r["category"],
                "department": r["department"],
                "check_in": r["check_in"] or "-",
                "check_out": r["check_out"] or "-",
                "status": status,
                "color": color,
                "overtime_minutes": ot_minutes,
                "allowance_hours": allowance,
            }
        )
        status_counter[status] += 1
        total_field_ot_minutes += ot_minutes
        total_mgmt_allowance_hours += allowance
        dept_summary.setdefault(r["department"], Counter())[status] += 1

    return {
        "work_date": target_date.isoformat(),
        "total": len(people),
        "people": people,
        "summary": sorted(status_counter.items(), key=lambda kv: -kv[1]),
        "dept_summary": {dept: dict(cnt) for dept, cnt in dept_summary.items()},
        "total_field_overtime_hours": round(total_field_ot_minutes / 60, 2),
        "total_management_allowance_hours": round(total_mgmt_allowance_hours, 2),
        "legend": {**ATTENDANCE_CODES, **{k: {"color": v, "desc": k} for k, v in AUX_STATUS_COLORS.items()}},
    }
