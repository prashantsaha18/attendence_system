from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.database import db, User, Employee
from services.face_service import face_service

employees_bp = Blueprint("employees", __name__, url_prefix="/api/employees")

ALLOWED_TYPES = {"png", "jpg", "jpeg", "webp"}


def _require_admin():
    user = User.query.get(get_jwt_identity())
    if not user or not user.is_admin:
        return None, jsonify({"error": "Admin access required."}), 403
    return user, None, None


def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_TYPES


@employees_bp.get("/")
@jwt_required()
def list_employees():
    user, err, code = _require_admin()
    if err:
        return err, code

    dept        = request.args.get("department")
    active_only = request.args.get("active", "true").lower() == "true"
    q = Employee.query
    if active_only:
        q = q.filter_by(is_active=True)
    if dept:
        q = q.filter_by(department=dept)

    employees = q.order_by(Employee.name).all()
    return jsonify({"employees": [e.to_dict() for e in employees], "total": len(employees)})


@employees_bp.post("/")
@jwt_required()
def create_employee():
    user, err, code = _require_admin()
    if err:
        return err, code

    data = request.get_json(silent=True) or {}
    for field in ["employee_id", "name", "email"]:
        if not data.get(field):
            return jsonify({"error": f"'{field}' is required."}), 400

    if Employee.query.filter_by(employee_id=data["employee_id"]).first():
        return jsonify({"error": "Employee ID already exists."}), 409
    if Employee.query.filter_by(email=data["email"]).first():
        return jsonify({"error": "Email already registered."}), 409

    emp = Employee(
        employee_id=data["employee_id"],
        name=data["name"],
        email=data["email"],
        department=data.get("department", "General"),
        designation=data.get("designation", "Employee"),
        phone=data.get("phone"),
    )
    db.session.add(emp)
    db.session.commit()
    return jsonify({"message": "Employee created.", "employee": emp.to_dict()}), 201


@employees_bp.get("/<int:emp_id>")
@jwt_required()
def get_employee(emp_id):
    user, err, code = _require_admin()
    if err:
        return err, code
    emp = Employee.query.get_or_404(emp_id)
    return jsonify(emp.to_dict())


@employees_bp.put("/<int:emp_id>")
@jwt_required()
def update_employee(emp_id):
    user, err, code = _require_admin()
    if err:
        return err, code

    emp  = Employee.query.get_or_404(emp_id)
    data = request.get_json(silent=True) or {}
    for field in ["name", "email", "department", "designation", "phone", "is_active"]:
        if field in data:
            setattr(emp, field, data[field])
    db.session.commit()
    return jsonify({"message": "Updated.", "employee": emp.to_dict()})


@employees_bp.delete("/<int:emp_id>")
@jwt_required()
def delete_employee(emp_id):
    user, err, code = _require_admin()
    if err:
        return err, code

    emp = Employee.query.get_or_404(emp_id)
    emp.is_active = False
    # also deactivate their login if they have one
    if emp.user:
        emp.user.is_active = False
    face_service.remove_employee(emp.employee_id)
    db.session.commit()
    return jsonify({"message": "Employee deactivated."})


@employees_bp.post("/<int:emp_id>/register-face")
@jwt_required()
def register_face(emp_id):
    user, err, code = _require_admin()
    if err:
        return err, code

    emp = Employee.query.get_or_404(emp_id)
    if "photo" not in request.files:
        return jsonify({"error": "No photo uploaded."}), 400

    photo = request.files["photo"]
    if not allowed_file(photo.filename):
        return jsonify({"error": "Only PNG, JPG, WEBP photos are accepted."}), 400

    image_bytes = photo.read()
    if len(image_bytes) > 10 * 1024 * 1024:
        return jsonify({"error": "Photo must be under 10MB."}), 413

    try:
        count = face_service.register_employee(emp.employee_id, image_bytes)
    except ValueError as e:
        return jsonify({"error": str(e)}), 422

    return jsonify({
        "message": f"Face registered. {count} encoding(s) saved.",
        "employee": emp.to_dict(),
    })


@employees_bp.delete("/<int:emp_id>/register-face")
@jwt_required()
def remove_face(emp_id):
    user, err, code = _require_admin()
    if err:
        return err, code

    emp     = Employee.query.get_or_404(emp_id)
    removed = face_service.remove_employee(emp.employee_id)
    return jsonify({"message": "Face data removed." if removed else "No face data found."})


@employees_bp.get("/departments/list")
@jwt_required()
def departments():
    user, err, code = _require_admin()
    if err:
        return err, code

    rows = (
        db.session.query(Employee.department)
        .filter_by(is_active=True)
        .distinct()
        .all()
    )
    return jsonify({"departments": [r[0] for r in rows]})
