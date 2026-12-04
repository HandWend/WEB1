"""근태 자동화 프로그램 설정값.

- 근태 코드 및 색상
- 관리직 부서별 정원
- 근무시간 / 초과근무 / 수당 규칙
"""
from __future__ import annotations

import os
from datetime import date, time
from pathlib import Path

# ---------------------------------------------------------------------------
# 근태 코드 (14종) : 코드명 -> (표시색상 HEX, 설명)
# 색상은 요청된 한국어 색상명을 근사한 HEX 값입니다. 사내 표준 컬러가 있다면
# 이 딕셔너리 값만 교체하면 전체 화면(양식)에 즉시 반영됩니다.
# ---------------------------------------------------------------------------
ATTENDANCE_CODES: dict[str, dict[str, str]] = {
    "입사":     {"color": "#39FF14", "desc": "입사(신규 채용/발령)",        "category": "인사발령"},
    "퇴사":     {"color": "#FF0000", "desc": "퇴사",                        "category": "인사발령"},
    "연차":     {"color": "#1E64FF", "desc": "연차휴가",                    "category": "휴가"},
    "생휴":     {"color": "#D3D3D3", "desc": "생리휴가",                    "category": "휴가"},
    "결근":     {"color": "#FF7FA6", "desc": "결근",                        "category": "이상근태"},
    "공상":     {"color": "#800080", "desc": "공상(산업재해) 휴가",          "category": "휴가"},
    "조퇴":     {"color": "#FFFF00", "desc": "조퇴",                        "category": "이상근태"},
    "지각":     {"color": "#9ACD32", "desc": "지각",                        "category": "이상근태"},
    "외출":     {"color": "#FF00FF", "desc": "외출",                        "category": "이상근태"},
    "경조":     {"color": "#FFA500", "desc": "경조휴가",                    "category": "휴가"},
    "무휴":     {"color": "#6F4E37", "desc": "무급휴가",                    "category": "휴가"},
    "교육":     {"color": "#FBCEB1", "desc": "교육/훈련",                   "category": "기타"},
    "출장":     {"color": "#22A559", "desc": "출장",                        "category": "기타"},
    "야간근무": {"color": "#008080", "desc": "야간근무",                    "category": "기타"},
}

# 정상 출근/미출근 등 시스템 운용상 필요한 보조 상태 (14종 코드 외 표시용)
AUX_STATUS_COLORS: dict[str, str] = {
    "정상":   "#FFFFFF",   # 정상 출근 (특이사항 없음)
    "출근전": "#F2F2F2",   # 아직 출근 시각 이전 / 미체크
    "미확인": "#EEEEEE",   # 근무일 종료 전, 출근기록 없음 (판정 대기)
}

# 수동 지정 근태코드: 사람이 이미 입력해두었으면 지각·결근 자동판정이 덮어쓰지 않음
# ('지각'은 자동판정 전용이라 제외)
LEAVE_CODES = set(ATTENDANCE_CODES.keys()) - {"지각"}

# ---------------------------------------------------------------------------
# 관리직 부서 정원 (총 62명) — 이 목록에 없는 인원은 전부 현장직으로 분류
# ---------------------------------------------------------------------------
MANAGEMENT_DEPARTMENTS: dict[str, int] = {
    "총무": 3,
    "회계": 2,
    "구매": 4,
    "영업": 6,
    "생산관리": 9,
    "개발": 5,
    "품질": 11,
    "공무": 7,
    "별정": 7,
    "환경": 2,
    "물류": 6,
}

TOTAL_HEADCOUNT = 200
MANAGEMENT_HEADCOUNT = sum(MANAGEMENT_DEPARTMENTS.values())  # 62
FIELD_HEADCOUNT = TOTAL_HEADCOUNT - MANAGEMENT_HEADCOUNT       # 138
FIELD_DEPARTMENT_NAME = "현장직"

CATEGORY_FIELD = "현장직"
CATEGORY_MANAGEMENT = "관리직"

# ---------------------------------------------------------------------------
# 근무시간 규칙
# ---------------------------------------------------------------------------
STANDARD_START = time(8, 30)
STANDARD_END = time(18, 0)
STANDARD_WORK_HOURS = 8.5  # 실 근무시간(휴게 제외)

# 현장직: 18:30부터 초과근무수당 지급, 단 2026-08-01 시행분부터 적용
FIELD_OT_START_TIME = time(18, 30)
FIELD_OT_EFFECTIVE_DATE = date(2026, 8, 1)

# 관리직: 토요일 근무 / 공휴일 근무 시 실근무시간만큼 수당 지급
MANAGEMENT_ALLOWANCE_DAYS = {"토요", "공휴"}

# 지각 판정 유예(분) — 표준 출근시각을 넘겨 체크인하면 지각으로 자동 표기
LATE_GRACE_MINUTES = 0

# 근무일 마감(결근 최종 확정) 시각 — 이 시각까지 출근기록/휴가코드가 전혀 없으면 결근으로 확정
DAY_FINALIZE_TIME = time(19, 0)

# ---------------------------------------------------------------------------
# 근태이상 분류 (엑셀 보고서 집계용)
# ---------------------------------------------------------------------------
# ATTENDANCE_CODES 의 category == "이상근태" 코드 (지각/조퇴/외출/결근)
ANOMALY_CODES = {code for code, meta in ATTENDANCE_CODES.items() if meta["category"] == "이상근태"}

# 하루 종일 자리에 없는 것이 정상인 코드 — "당일 출근 예정 인원" 산정 시 총원에서 제외
FULL_DAY_ABSENCE_CODES = {"연차", "생휴", "공상", "경조", "무휴", "교육", "출장", "퇴사"}

# ---------------------------------------------------------------------------
# 엑셀 보고서 자동 생성 — 하루 3회(출근/퇴근/자정) 로컬 폴더에 자동 저장
# ---------------------------------------------------------------------------
# 운영 PC의 실제 다운로드 폴더 등으로 저장하려면 환경변수로 지정:
#   export ATTENDANCE_EXCEL_DIR="/Users/me/Downloads"
EXCEL_OUTPUT_DIR = Path(
    os.environ.get("ATTENDANCE_EXCEL_DIR", str(Path(__file__).parent / "reports_output"))
)

# 하루 3회 자동 생성 시각: 출근 점검(지각자) / 퇴근 점검(조퇴자) / 자정 점검(잔업·야간근무자, 전일 마감 요약)
EXCEL_REPORT_SLOTS: list[tuple[time, str, str]] = [
    (time(8, 30), "checkin", "출근"),
    (time(18, 0), "checkout", "퇴근"),
    (time(0, 0), "midnight", "자정"),
]
