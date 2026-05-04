import io
import csv
import logging
from datetime import date, datetime, timedelta

from flask import Blueprint, request, jsonify, send_file
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import db, User, AttendanceRecord, Employee
from services.attendance_service import attendance_service

logger = logging.getLogger(__name__)
attendance_bp = Blueprint("attendance", __name__, url_prefix="/api/attendance")


def _require_admin():
    user = User.query.get(get_jwt_identity())
    if not user or not user.is_admin:
        return None, jsonify({"error": "Admin access required."}), 403
    return user, None, None


@attendance_bp.get("/summary")
@jwt_required()
def summary():
    _, err, code = _require_admin()
    if err:
        return err, code
    date_str = request.args.get("date")
    target   = date.fromisoformat(date_str) if date_str else date.today()
    return jsonify(attendance_service.daily_summary(target))


@attendance_bp.get("/summary/week")
@jwt_required()
def week_summary():
    _, err, code = _require_admin()
    if err:
        return err, code
    today     = date.today()
    summaries = [attendance_service.daily_summary(today - timedelta(days=i))
                 for i in range(7)]
    return jsonify({"week": summaries})


@attendance_bp.get("/today")
@jwt_required()
def today():
    _, err, code = _require_admin()
    if err:
        return err, code
    records = attendance_service.get_today_records()
    return jsonify({
        "date":    date.today().isoformat(),
        "records": [r.to_dict() for r in records],
        "count":   len(records),
    })


@attendance_bp.get("/range")
@jwt_required()
def date_range():
    _, err, code = _require_admin()
    if err:
        return err, code

    start_str = request.args.get("start", (date.today() - timedelta(days=30)).isoformat())
    end_str   = request.args.get("end",   date.today().isoformat())
    dept      = request.args.get("department")

    try:
        start = date.fromisoformat(start_str)
        end   = date.fromisoformat(end_str)
    except ValueError:
        return jsonify({"error": "Use YYYY-MM-DD date format."}), 400

    records = attendance_service.get_records_range(start, end, dept)
    return jsonify({
        "start": start_str, "end": end_str,
        "records": [r.to_dict() for r in records],
        "count":   len(records),
    })


@attendance_bp.post("/manual")
@jwt_required()
def manual_entry():
    _, err, code = _require_admin()
    if err:
        return err, code

    data       = request.get_json(silent=True) or {}
    emp_id_str = data.get("employee_id")
    status     = data.get("status", "present")
    target     = data.get("date", date.today().isoformat())

    emp = Employee.query.filter_by(employee_id=emp_id_str).first()
    if not emp:
        return jsonify({"error": "Employee not found."}), 404

    try:
        target_date = date.fromisoformat(target)
    except ValueError:
        return jsonify({"error": "Invalid date format."}), 400

    record = (AttendanceRecord.query
              .filter_by(employee_id=emp.id, date=target_date).first()
              or AttendanceRecord(employee_id=emp.id, date=target_date))

    record.status = status
    record.notes  = data.get("notes", "Manually entered by admin")
    if data.get("check_in"):
        record.check_in  = datetime.fromisoformat(data["check_in"])
    if data.get("check_out"):
        record.check_out = datetime.fromisoformat(data["check_out"])

    db.session.add(record)
    db.session.commit()
    return jsonify({"message": "Record saved.", "record": record.to_dict()})


@attendance_bp.delete("/<int:record_id>")
@jwt_required()
def delete_record(record_id):
    _, err, code = _require_admin()
    if err:
        return err, code
    record = AttendanceRecord.query.get_or_404(record_id)
    db.session.delete(record)
    db.session.commit()
    return jsonify({"message": "Record deleted."})


@attendance_bp.get("/export/csv")
@jwt_required()
def export_csv():
    _, err, code = _require_admin()
    if err:
        return err, code

    start_str = request.args.get("start", (date.today() - timedelta(days=30)).isoformat())
    end_str   = request.args.get("end",    date.today().isoformat())
    records   = attendance_service.get_records_range(
        date.fromisoformat(start_str), date.fromisoformat(end_str)
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Employee ID", "Name", "Department", "Date",
                     "Check In", "Check Out", "Status", "Work Hours", "Confidence"])
    for r in records:
        writer.writerow([
            r.employee.employee_id,
            r.employee.name,
            r.employee.department,
            r.date,
            r.check_in.strftime("%H:%M:%S")  if r.check_in  else "",
            r.check_out.strftime("%H:%M:%S") if r.check_out else "",
            r.status,
            r.work_hours or "",
            f"{r.confidence:.2%}" if r.confidence else "",
        ])

    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"attendance_{start_str}_{end_str}.csv",
    )


@attendance_bp.get("/stats")
@jwt_required()
def stats():
    _, err, code = _require_admin()
    if err:
        return err, code

    days    = int(request.args.get("days", 30))
    since   = date.today() - timedelta(days=days)
    records = AttendanceRecord.query.filter(AttendanceRecord.date >= since).all()
    total   = len(records)
    present = sum(1 for r in records if r.status in ("present", "late"))
    late    = sum(1 for r in records if r.status == "late")
    absent  = sum(1 for r in records if r.status == "absent")
    hours_list = [r.work_hours for r in records if r.work_hours]
    avg_hours  = round(sum(hours_list) / len(hours_list), 2) if hours_list else None

    return jsonify({
        "period_days":     days,
        "total_records":   total,
        "present":         present,
        "late":            late,
        "absent":          absent,
        "avg_work_hours":  avg_hours,
        "attendance_rate": round((present / total * 100) if total else 0, 1),
    })
