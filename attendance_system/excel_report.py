"""엑셀(.xlsx) 근태 요약 보고서 생성.

하루 3회 자동 생성되는 보고서의 워크북 작성 로직.
  - 08:30 출근 점검: 지각자 파악
  - 18:00 퇴근 점검: 조퇴자 파악
  - 00:00 자정 점검: 잔업/야간근무자 파악 (전일 마감 요약 기준)

각 보고서는 "요약" 시트(직군별/부서별 인원, 근태이상 종류별 집계, 출근율)와
체크포인트별 특화 시트(지각자/조퇴자/잔업자)로 구성된다.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

import reports
from config import (
    ANOMALY_CODES,
    ATTENDANCE_CODES,
    EXCEL_OUTPUT_DIR,
    FIELD_DEPARTMENT_NAME,
    FULL_DAY_ABSENCE_CODES,
    MANAGEMENT_DEPARTMENTS,
)

SLOT_LABELS = {"checkin": "출근", "checkout": "퇴근", "midnight": "자정"}

_HEADER_FILL = PatternFill("solid", fgColor="2B3A55")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_THIN = Side(style="thin", color="DDDDDD")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_TITLE_FONT = Font(bold=True, size=14)
_SECTION_FONT = Font(bold=True)


def _style_header_row(ws: Worksheet, row: int, n_cols: int) -> None:
    for col in range(1, n_cols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = _BORDER


def _autosize(ws: Worksheet) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            widths[cell.column] = max(widths.get(cell.column, 8), len(str(cell.value)) + 2)
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = min(width, 40)


def _status_fill(status: str) -> Optional[PatternFill]:
    meta = ATTENDANCE_CODES.get(status)
    if not meta:
        return None
    return PatternFill("solid", fgColor=meta["color"].lstrip("#"))


def _write_table(ws: Worksheet, headers: list[str], rows: list[list], start_row: int) -> int:
    for j, h in enumerate(headers, start=1):
        ws.cell(row=start_row, column=j, value=h)
    _style_header_row(ws, start_row, len(headers))
    for i, row in enumerate(rows, start=start_row + 1):
        for j, val in enumerate(row, start=1):
            ws.cell(row=i, column=j, value=val).border = _BORDER
    return start_row + len(rows)


def _dept_count_rows(people: list[dict]) -> list[list]:
    counts: dict[str, int] = {}
    for p in people:
        counts[p["department"]] = counts.get(p["department"], 0) + 1
    order = [FIELD_DEPARTMENT_NAME, *MANAGEMENT_DEPARTMENTS.keys()]
    return [[d, counts[d]] for d in order if d in counts]


def _anomaly_summary(people: list[dict]) -> tuple[list[dict], dict[str, int]]:
    anomalies = [p for p in people if p["status"] in ANOMALY_CODES]
    counts: dict[str, int] = {}
    for p in anomalies:
        counts[p["status"]] = counts.get(p["status"], 0) + 1
    return anomalies, counts


def _add_summary_sheet(wb: Workbook, slot_label: str, basis_date: str, people: list[dict]) -> list[dict]:
    ws = wb.active
    ws.title = "요약"
    ws.cell(row=1, column=1, value=f"근태 요약 보고서 — {slot_label} 점검").font = _TITLE_FONT
    ws.cell(row=2, column=1, value=f"기준일: {basis_date}  ·  생성시각: {datetime.now():%Y-%m-%d %H:%M:%S}")

    total = len(people)
    full_day_absent = [p for p in people if p["status"] in FULL_DAY_ABSENCE_CODES]
    expected = total - len(full_day_absent)
    checked_in = sum(1 for p in people if p.get("check_in", "-") not in (None, "-"))
    attendance_rate = f"{checked_in / expected * 100:.1f}%" if expected else "-"
    anomalies, anomaly_counts = _anomaly_summary(people)
    field_count = sum(1 for p in people if p["category"] == FIELD_DEPARTMENT_NAME)
    mgmt_count = total - field_count

    kv_rows = [
        ["총 인원", total],
        ["현장직", field_count],
        [f"관리직({len(MANAGEMENT_DEPARTMENTS)}개 부서)", mgmt_count],
        ["당일 출근 예정 인원", expected],
        ["당일 실제 출근 인원", checked_in],
        ["출근율", attendance_rate],
        ["근태이상자 수", len(anomalies)],
    ]
    for code in sorted(ANOMALY_CODES):
        kv_rows.append([f"  · {code}", anomaly_counts.get(code, 0)])

    r = 4
    next_row = _write_table(ws, ["구분", "값"], kv_rows, r)

    r2 = next_row + 3
    ws.cell(row=r2, column=1, value="부서별 인원").font = _SECTION_FONT
    _write_table(ws, ["부서", "인원"], _dept_count_rows(people), r2 + 1)

    _autosize(ws)
    return anomalies


def _add_people_sheet(wb: Workbook, title: str, people: list[dict]) -> Worksheet:
    ws = wb.create_sheet(title)
    headers = ["사번", "성명", "구분", "부서", "출근시각", "상태"]
    rows = [[p["emp_id"], p["name"], p["category"], p["department"], p.get("check_in", "-"), p["status"]] for p in people]
    _write_table(ws, headers, rows, 1)
    status_col = headers.index("상태") + 1
    for i, p in enumerate(people, start=2):
        fill = _status_fill(p["status"])
        if fill:
            ws.cell(row=i, column=status_col).fill = fill
    if not people:
        ws.cell(row=2, column=1, value="(해당 인원 없음)")
    _autosize(ws)
    return ws


def build_workbook(slot: str, now: Optional[datetime] = None) -> Workbook:
    """slot: 'checkin'(08:30 지각자) | 'checkout'(18:00 조퇴자) | 'midnight'(00:00 잔업자)"""
    now = now or datetime.now()
    wb = Workbook()
    slot_label = SLOT_LABELS.get(slot, slot)

    if slot == "midnight":
        target_date = now.date() - timedelta(days=1)
        daily = reports.build_daily_report(target_date)
        people = daily["people"]
        _add_summary_sheet(wb, slot_label, target_date.isoformat(), people)
        anomalies, _ = _anomaly_summary(people)
        _add_people_sheet(wb, "근태이상자", anomalies)
        overtime_people = reports.fetch_still_clocked_in(target_date)
        _add_people_sheet(wb, "잔업자(미퇴근)", overtime_people)
    else:
        data = reports.build_checkin_report(now=now)
        people = data["people"]
        anomalies = _add_summary_sheet(wb, slot_label, data["work_date"], people)
        _add_people_sheet(wb, "근태이상자", anomalies)
        target_status = "지각" if slot == "checkin" else "조퇴"
        focused = [p for p in people if p["status"] == target_status]
        _add_people_sheet(wb, f"{target_status}자", focused)

    return wb


def save_report(slot: str, now: Optional[datetime] = None) -> Path:
    now = now or datetime.now()
    wb = build_workbook(slot, now)
    EXCEL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"근태보고_{now:%Y-%m-%d}_{SLOT_LABELS.get(slot, slot)}.xlsx"
    path = EXCEL_OUTPUT_DIR / filename
    wb.save(path)
    return path
