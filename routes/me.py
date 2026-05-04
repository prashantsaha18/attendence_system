"""
Employee self-service routes.
Employees can only see and interact with their own data.
"""

from datetime import date, timedelta
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import db, User, AttendanceRecord, Employee

me_bp = Blueprint("me", __name__, url_prefix="/api/me")


def _get_employee():
    """Helper: get the employee record for the logged-in user."""
    user = User.query.get(get_jwt_identity())
    if not user or not user.employee:
        return None, jsonify({"error": "No employee profile linked to your account."}), 403
    return user.employee, None, None


# today's attendance status for the logged-in employee
@me_bp.get("/today")
@jwt_required()
def my_today():
    emp, err, code = _get_employee()
    if err:
        return err, code

    record = AttendanceRecord.query.filter_by(
        employee_id=emp.id, date=date.today()
    ).first()

    return jsonify({
        "date":     date.today().isoformat(),
        "employee": emp.to_dict(),
        "record":   record.to_dict() if record else None,
        "status":   record.status if record else "not_marked",
    })


# attendance history for the last N days
@me_bp.get("/attendance")
@jwt_required()
def my_attendance():
    emp, err, code = _get_employee()
    if err:
        return err, code

    days  = int(request.args.get("days", 30))
    since = date.today() - timedelta(days=days)

    records = (
        AttendanceRecord.query
        .filter(
            AttendanceRecord.employee_id == emp.id,
            AttendanceRecord.date >= since,
        )
        .order_by(AttendanceRecord.date.desc())
        .all()
    )

    return jsonify({
        "days":    days,
        "records": [r.to_dict() for r in records],
        "count":   len(records),
    })


# personal stats — present count, late count, percentage etc.
@me_bp.get("/stats")
@jwt_required()
def my_stats():
    emp, err, code = _get_employee()
    if err:
        return err, code

    days    = int(request.args.get("days", 30))
    since   = date.today() - timedelta(days=days)
    records = AttendanceRecord.query.filter(
        AttendanceRecord.employee_id == emp.id,
        AttendanceRecord.date >= since,
    ).all()

    total        = len(records)
    present      = sum(1 for r in records if r.status in ("present", "late"))
    late         = sum(1 for r in records if r.status == "late")
    absent       = sum(1 for r in records if r.status == "absent")
    hours_list   = [r.work_hours for r in records if r.work_hours]
    avg_hours    = round(sum(hours_list) / len(hours_list), 2) if hours_list else 0

    # working days in the period (weekdays only)
    working_days = sum(
        1 for i in range(days)
        if (date.today() - timedelta(days=i)).weekday() < 5
    )

    return jsonify({
        "days":             days,
        "working_days":     working_days,
        "total_records":    total,
        "present":          present,
        "late":             late,
        "absent":           absent,
        "avg_work_hours":   avg_hours,
        "attendance_rate":  round((present / working_days * 100) if working_days else 0, 1),
    })


# week summary — one row per day for the last 7 days
@me_bp.get("/week")
@jwt_required()
def my_week():
    emp, err, code = _get_employee()
    if err:
        return err, code

    week = []
    for i in range(6, -1, -1):
        d      = date.today() - timedelta(days=i)
        record = AttendanceRecord.query.filter_by(employee_id=emp.id, date=d).first()
        week.append({
            "date":       d.isoformat(),
            "day":        d.strftime("%a"),
            "is_weekend": d.weekday() >= 5,
            "record":     record.to_dict() if record else None,
            "status":     record.status if record else ("weekend" if d.weekday() >= 5 else "absent"),
        })

    return jsonify({"week": week})


# employee's own profile
@me_bp.get("/profile")
@jwt_required()
def my_profile():
    user = User.query.get(get_jwt_identity())
    if not user:
        return jsonify({"error": "Not found."}), 404

    data = user.to_dict()
    if user.employee:
        data["employee"] = user.employee.to_dict()
    return jsonify(data)
