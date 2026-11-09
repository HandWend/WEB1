"""근태 자동화 프로그램 - Flask 웹 서버.

라우트
-----
GET  /                          대시보드(두 양식 링크)
GET  /checkin                   출근 보고용 양식(당일, 실시간 자동 갱신)
GET  /api/checkin-report        위 화면이 폴링하는 JSON API
GET  /daily                     전일(또는 ?date=YYYY-MM-DD) 근태 보고용 양식
POST /api/checkin                직원 체크인 기록 {emp_id, time?}
POST /api/checkout               직원 체크아웃 기록 {emp_id, time?}
POST /api/attendance             수동 근태코드 지정 {emp_id, date?, status_code, note?}
POST /api/run-auto-update        자동판정 즉시 1회 실행(관리용)
GET  /reports                    자동 생성된 엑셀 보고서 목록(다운로드 링크)
GET  /reports/<filename>         엑셀 보고서 다운로드
POST /api/excel-report/run       엑셀 보고서 즉시 1회 생성(관리용) ?slot=checkin|checkout|midnight
"""
from __future__ import annotations

from datetime import date, datetime, time as dtime

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

import engine
import excel_report
from config import ATTENDANCE_CODES, EXCEL_OUTPUT_DIR, EXCEL_REPORT_SLOTS
from db import init_db
from excel_scheduler import ExcelReportScheduler
from reports import build_checkin_report, build_daily_report

app = Flask(__name__)
scheduler = engine.AttendanceScheduler(interval_seconds=30)
excel_scheduler = ExcelReportScheduler()


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d").date()


def _parse_time(value: str | None) -> dtime:
    if not value:
        return datetime.now().time().replace(microsecond=0)
    return datetime.strptime(value, "%H:%M:%S").time()


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/checkin")
def checkin_page():
    return render_template("checkin_report.html", data=build_checkin_report())


@app.route("/api/checkin-report")
def api_checkin_report():
    return jsonify(build_checkin_report())


@app.route("/daily")
def daily_page():
    target = _parse_date(request.args.get("date"))
    data = build_daily_report(target)
    return render_template("daily_report.html", data=data)


@app.route("/api/checkin", methods=["POST"])
def api_checkin():
    payload = request.get_json(force=True)
    emp_id = payload["emp_id"]
    if not engine.employee_exists(emp_id):
        return jsonify({"ok": False, "error": f"존재하지 않는 사번: {emp_id}"}), 404
    t = _parse_time(payload.get("time"))
    engine.record_check_in(emp_id, date.today(), t)
    engine.run_auto_update()
    return jsonify({"ok": True, "emp_id": emp_id, "check_in": t.strftime("%H:%M:%S")})


@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    payload = request.get_json(force=True)
    emp_id = payload["emp_id"]
    if not engine.employee_exists(emp_id):
        return jsonify({"ok": False, "error": f"존재하지 않는 사번: {emp_id}"}), 404
    t = _parse_time(payload.get("time"))
    engine.record_check_out(emp_id, date.today(), t)
    engine.run_auto_update()
    return jsonify({"ok": True, "emp_id": emp_id, "check_out": t.strftime("%H:%M:%S")})


@app.route("/api/attendance", methods=["POST"])
def api_attendance():
    payload = request.get_json(force=True)
    emp_id = payload["emp_id"]
    if not engine.employee_exists(emp_id):
        return jsonify({"ok": False, "error": f"존재하지 않는 사번: {emp_id}"}), 404
    status_code = payload["status_code"]
    if status_code not in ATTENDANCE_CODES:
        return jsonify({"ok": False, "error": f"알 수 없는 근태코드: {status_code}"}), 400
    work_date = _parse_date(payload.get("date")) or date.today()
    engine.set_status_code(emp_id, work_date, status_code, note=payload.get("note", ""))
    return jsonify({"ok": True, "emp_id": emp_id, "status_code": status_code})


@app.route("/api/run-auto-update", methods=["POST"])
def api_run_auto_update():
    n = engine.run_auto_update()
    return jsonify({"ok": True, "evaluated": n})


@app.route("/reports")
def list_reports():
    files = []
    if EXCEL_OUTPUT_DIR.exists():
        files = sorted((f.name for f in EXCEL_OUTPUT_DIR.glob("*.xlsx")), reverse=True)
    slots = [{"time": t.strftime("%H:%M"), "slot": slot, "label": label} for t, slot, label in EXCEL_REPORT_SLOTS]
    return render_template("reports_list.html", files=files, slots=slots, output_dir=str(EXCEL_OUTPUT_DIR))


@app.route("/reports/<filename>")
def download_report(filename):
    if "/" in filename or "\\" in filename:
        abort(404)
    return send_from_directory(EXCEL_OUTPUT_DIR, filename, as_attachment=True)


@app.route("/api/excel-report/run", methods=["POST"])
def api_run_excel_report():
    slot = request.args.get("slot", "checkin")
    valid_slots = {s for _, s, _ in EXCEL_REPORT_SLOTS}
    if slot not in valid_slots:
        return jsonify({"ok": False, "error": f"slot은 {', '.join(sorted(valid_slots))} 중 하나여야 합니다"}), 400
    path = excel_report.save_report(slot)
    return jsonify({"ok": True, "slot": slot, "path": str(path)})


if __name__ == "__main__":
    init_db()
    scheduler.start()
    excel_scheduler.start()
    app.run(host="0.0.0.0", port=5000, debug=False)
