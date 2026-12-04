"""엑셀 근태 보고서 자동 생성 스케줄러.

config.EXCEL_REPORT_SLOTS 에 정의된 시각(기본: 08:30 출근 / 18:00 퇴근 /
00:00 자정)에 하루 1회씩 excel_report.save_report() 를 실행해 로컬 폴더
(config.EXCEL_OUTPUT_DIR)에 .xlsx 파일을 자동으로 저장한다.
"""
from __future__ import annotations

import threading
from datetime import date, datetime
from typing import Optional

import excel_report
from config import EXCEL_REPORT_SLOTS


class ExcelReportScheduler:
    def __init__(self, check_interval_seconds: int = 20):
        self.check_interval_seconds = check_interval_seconds
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._last_fired: dict[str, date] = {}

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
            now = datetime.now()
            for target_time, slot, _label in EXCEL_REPORT_SLOTS:
                if now.hour == target_time.hour and now.minute == target_time.minute:
                    if self._last_fired.get(slot) != now.date():
                        self._fire(slot, now)
                        self._last_fired[slot] = now.date()
            self._stop_event.wait(self.check_interval_seconds)

    def _fire(self, slot: str, now: datetime) -> None:
        try:
            path = excel_report.save_report(slot, now)
            print(f"[ExcelReportScheduler] {slot} 보고서 생성: {path}")
        except Exception as exc:  # pragma: no cover - 운영 중 예외 로깅용
            print(f"[ExcelReportScheduler] {slot} 생성 오류: {exc}")
