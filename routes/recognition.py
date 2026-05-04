import base64
import logging

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import User, Employee
from services.face_service import face_service
from services.attendance_service import attendance_service

logger = logging.getLogger(__name__)
recognize_bp = Blueprint("recognize", __name__, url_prefix="/api/recognize")


def get_image_bytes() -> bytes:
    if "photo" in request.files:
        return request.files["photo"].read()
    data = request.get_json(silent=True) or {}
    if "image" in data:
        raw = data["image"]
        if raw.startswith("data:image"):
            raw = raw.split(",", 1)[1]
        return base64.b64decode(raw)
    raise ValueError("No image provided.")


# public endpoint — kiosk posts frames here (no login required)
@recognize_bp.post("/")
def recognize():
    client_ip = request.headers.get("X-Forwarded-For", request.remote_addr)

    try:
        image_bytes = get_image_bytes()
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    try:
        results = face_service.recognize(image_bytes)
    except Exception as e:
        logger.error("recognition error: %s", e)
        return jsonify({"error": "Recognition failed.", "detail": str(e)}), 500

    if not results:
        return jsonify({"recognized": False, "message": "No face detected."}), 200

    response_data = []
    for r in results:
        if not r["employee_id"]:
            attendance_service.log_recognition(None, False, r["confidence"], "unknown", client_ip)
            response_data.append({
                "recognized": False,
                "confidence": r["confidence"],
                "message":    "Face not recognised.",
            })
            continue

        if r["on_cooldown"]:
            emp = Employee.query.filter_by(employee_id=r["employee_id"]).first()
            response_data.append({
                "recognized":    True,
                "on_cooldown":   True,
                "employee_id":   r["employee_id"],
                "employee_name": emp.name if emp else "Unknown",
                "confidence":    r["confidence"],
                "message":       "Already marked. Please wait a few minutes.",
            })
            continue

        emp = Employee.query.filter_by(employee_id=r["employee_id"], is_active=True).first()
        if not emp:
            response_data.append({"recognized": False, "message": "Employee not found."})
            continue

        record = attendance_service.check_in(emp, r["confidence"], client_ip)
        face_service.mark_cooldown(emp.employee_id)
        attendance_service.log_recognition(emp, True, r["confidence"], "check_in", client_ip)

        response_data.append({
            "recognized":    True,
            "on_cooldown":   False,
            "employee_id":   emp.employee_id,
            "employee_name": emp.name,
            "department":    emp.department,
            "confidence":    r["confidence"],
            "action":        "check_in",
            "record":        record.to_dict(),
        })

    return jsonify({"results": response_data, "faces_detected": len(results)})


@recognize_bp.post("/checkout")
def checkout():
    client_ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    try:
        image_bytes = get_image_bytes()
        results     = face_service.recognize(image_bytes)
    except Exception as e:
        return jsonify({"error": str(e)}), 400

    if not results or not results[0]["employee_id"]:
        return jsonify({"recognized": False, "message": "Face not recognised."}), 200

    r   = results[0]
    emp = Employee.query.filter_by(employee_id=r["employee_id"], is_active=True).first()
    if not emp:
        return jsonify({"error": "Employee not found."}), 404

    record = attendance_service.check_out(emp, r["confidence"], client_ip)
    face_service.clear_cooldown(emp.employee_id)

    return jsonify({
        "recognized":    True,
        "employee_name": emp.name,
        "action":        "check_out",
        "record":        record.to_dict(),
    })


@recognize_bp.get("/logs")
@jwt_required()
def recognition_logs():
    user = User.query.get(get_jwt_identity())
    if not user or not user.is_admin:
        return jsonify({"error": "Admin access required."}), 403
    limit = min(int(request.args.get("limit", 50)), 200)
    logs  = attendance_service.recent_logs(limit)
    return jsonify({"logs": [l.to_dict() for l in logs]})


@recognize_bp.get("/status")
def status():
    return jsonify({
        "face_recognition_available": face_service.is_available,
        "registered_employees":       face_service.registered_count,
        "tolerance":                  face_service.tolerance,
    })
