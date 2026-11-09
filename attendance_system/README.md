# 근태 자동화 프로그램

인원 200명(현장직 138명 / 관리직 62명, 11개 부서)의 근태를 시간에 따라 자동
판정하고, "출근 보고용 양식"(당일)과 "전일 근태 보고용 양식"(전일)을
실시간으로 갱신해서 보여주는 Python(Flask) 기반 프로그램입니다.

## 설계 개요

### 1. 인원 분류
- 총원 200명
- 관리직 62명: `config.MANAGEMENT_DEPARTMENTS` 정원대로 11개 부서 배정
  (총무3·회계2·구매4·영업6·생산관리9·개발5·품질11·공무7·별정7·환경2·물류6)
- 관리직 부서 정원에 해당하지 않는 나머지 138명은 전부 **현장직**으로 분류
- 시드 데이터(`names.py`)는 요청사항에 맞춰 현장직=한국 위인, 관리직=한국
  연예인 이름을 예시로 사용한 표본 데이터입니다. 실제 운영 시 `seed_employees.py`
  를 실제 인사 데이터(CSV 등)로 교체해서 사용하세요.

### 2. 근태 코드 14종 (색상 포함)
`config.ATTENDANCE_CODES` 에 코드-색상-설명이 정의되어 있으며, 화면(양식)
색상 배지는 전부 이 딕셔너리 값을 참조합니다. 색상만 바꾸면 전체 화면에
즉시 반영됩니다.

| 코드 | 색상(요청 색상명) |
|---|---|
| 입사 | 형광초록 |
| 퇴사 | 빨강 |
| 연차 | 파랑 |
| 생휴 | 연회색 |
| 결근 | 분홍 |
| 공상 | 보라 |
| 조퇴 | 노랑 |
| 지각 | 연두 |
| 외출 | 자홍 |
| 경조 | 주황 |
| 무휴 | 고동 |
| 교육 | 살구 |
| 출장 | 초록 |
| 야간근무 | 청록 |

### 3. 근무시간 / 수당 규칙 (`config.py`)
- 표준 근무시간: 08:30 ~ 18:00 (실근무 8.5시간)
- **현장직**: 18:30 이후 근무분부터 초과근무수당 지급, **2026-08-01 시행분부터** 적용
  (`FIELD_OT_START_TIME`, `FIELD_OT_EFFECTIVE_DATE`)
- **관리직**: 토요일/공휴일 근무 시 실근무시간만큼 토요수당·공휴수당 지급
  (휴게 1시간 차감 후 산정, `holidays` 테이블 기준으로 공휴일 판정)

### 4. 자동 판정 엔진 (`engine.py`)
시간 경과에 따라 근태 이상 인원을 자동으로 갱신합니다.
- 표준 출근시각(08:30) 이후에 체크인하면 자동으로 **지각** 처리
- 근무일 마감시각(기본 19:00, `DAY_FINALIZE_TIME`)까지 체크인/휴가코드가
  전혀 없으면 자동으로 **결근** 확정
- 이미 사람이 수동으로 입력한 휴가성 코드(연차/공상/경조 등)는 자동판정이
  덮어쓰지 않음
- `AttendanceScheduler` 가 30초 주기로 `run_auto_update()` 를 백그라운드
  스레드에서 재실행 → 보고 양식이 시간 흐름에 따라 실시간으로 갱신됨

### 5. 보고 양식 2종 (Flask, `templates/`)
- **`/checkin`** 출근 보고용 양식: 당일 200명 전원의 실시간 출근 현황.
  화면이 15초 주기로 `/api/checkin-report` 를 폴링해서 표만 갱신(전체
  새로고침 없음). 미체크인 인원은 출근 전(회색)→미확인→지각/결근 순으로
  자동 전환.
- **`/daily?date=YYYY-MM-DD`** 전일 근태 보고용 양식: 지정일(기본 어제)
  전원의 최종 근태 14종 코드 집계, 현장직 초과근무 합계, 관리직 토요/공휴
  수당 대상시간 합계를 함께 표시.

### 6. 엑셀 보고서 자동 생성 (`excel_report.py`, `excel_scheduler.py`)
하루 **3회** 자동으로 `.xlsx` 파일을 생성해 로컬 폴더(`config.EXCEL_OUTPUT_DIR`,
기본값 `attendance_system/reports_output/`)에 저장합니다. 브라우저를 열어둘
필요 없이 서버(백그라운드 스레드)가 지정 시각에 자동으로 저장합니다.

| 시각 | 점검 목적 | 특화 시트 |
|---|---|---|
| 08:30 (출근) | 지각자 없는지 확인 | 지각자 |
| 18:00 (퇴근) | 조퇴자 파악 | 조퇴자 |
| 00:00 (자정) | 잔업/야간근무자 파악 (전일 마감 기준) | 잔업자(미퇴근) |

모든 보고서는 공통으로 **요약 시트**(총 인원, 현장직/관리직 인원, 부서별
인원, 당일 출근 예정 인원, 당일 실제 출근 인원, 출근율, 근태이상자 수와
종류별 집계)와 **근태이상자 시트**(지각/조퇴/외출/결근 전체 목록)를 포함합니다.

- 실제 PC의 다운로드 폴더 등 원하는 위치에 저장하려면 환경변수로 지정:
  ```bash
  export ATTENDANCE_EXCEL_DIR="/Users/내이름/Downloads"
  ```
- 자정(00:00) 보고서의 "잔업자"는 전일 기준으로 **체크인은 했지만 아직
  체크아웃하지 않은 인원**입니다(사전 등록된 `야간근무` 코드 포함). 자정은
  실제로 야간근무자가 근무 중인 시점이므로, 사전 신청 확인이 아니라
  "지금 누가 아직 퇴근하지 않았는지"를 점검하는 용도입니다.
- 웹 화면 `/reports` 에서 생성된 파일을 내려받거나, 테스트용으로 즉시
  1회 생성할 수 있습니다.

## 실행 방법

```bash
cd attendance_system
python -m venv .venv && source .venv/bin/activate   # 선택
pip install -r requirements.txt

python seed_employees.py --reset   # 200명 시드 데이터 생성
python seed_holidays.py            # 공휴일 샘플 데이터 적재

python app.py                      # http://localhost:5000
```

브라우저에서 `/` (대시보드), `/checkin` (출근 보고), `/daily` (전일 근태
보고)로 접속합니다.

### 테스트용 API (실제 단말/생체인식기 연동 전 시뮬레이션)

```bash
# 체크인
curl -X POST http://localhost:5000/api/checkin \
  -H "Content-Type: application/json" \
  -d '{"emp_id":"F-001","time":"08:45:00"}'

# 체크아웃
curl -X POST http://localhost:5000/api/checkout \
  -H "Content-Type: application/json" \
  -d '{"emp_id":"F-001","time":"19:00:00"}'

# 연차 등 수동 근태코드 지정
curl -X POST http://localhost:5000/api/attendance \
  -H "Content-Type: application/json" \
  -d '{"emp_id":"M-총무-001","status_code":"연차"}'

# 엑셀 보고서 즉시 1회 생성(테스트용) — slot: checkin | checkout | midnight
curl -X POST "http://localhost:5000/api/excel-report/run?slot=checkin"
```

## 파일 구성

```
attendance_system/
├── config.py            # 근태코드/색상, 부서정원, 근무시간, 수당규칙
├── models.py             # Employee / AttendanceRecord 데이터 모델
├── db.py                 # SQLite 스키마 및 연결
├── names.py               # 시드용 성명 표본 (위인/연예인)
├── seed_employees.py      # 200명 마스터 데이터 생성
├── holidays_sample.py     # 공휴일 표본(고정일자만 포함, 음력연휴는 갱신 필요)
├── seed_holidays.py       # 공휴일 데이터 적재
├── engine.py              # 시간 기반 자동 판정 엔진 + 백그라운드 스케줄러
├── reports.py             # 보고 양식 데이터 조립
├── excel_report.py        # 엑셀(.xlsx) 보고서 작성
├── excel_scheduler.py      # 하루 3회(08:30/18:00/00:00) 엑셀 자동 생성 스케줄러
├── app.py                 # Flask 라우트
├── templates/             # base / index / checkin_report / daily_report / reports_list
├── data/attendance.db     # SQLite (실행 시 자동 생성, git에는 포함 안 함)
└── reports_output/        # 자동 생성된 엑셀 보고서(실행 시 자동 생성, git에는 포함 안 함)
```

## 실제 운영 전환 시 고려사항
- 실제 임직원 명단으로 `employees` 테이블 데이터 교체 (`seed_employees.py`
  를 CSV 임포트 방식으로 변경 권장)
- 실제 회사 공휴일 캘린더로 `holidays` 테이블 갱신(특히 음력 연휴)
- 출퇴근 체크인은 지문/카드 단말, ERP 등 실제 시스템과 연동하도록
  `/api/checkin`, `/api/checkout` 을 호출하는 연동 모듈 추가
- 운영 배포 시 `app.run()` 대신 gunicorn 등 운영용 WSGI 서버 사용
