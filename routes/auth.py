from datetime import datetime
from flask import Blueprint, request, jsonify
from flask_jwt_extended import (
    create_access_token, create_refresh_token,
    jwt_required, get_jwt_identity, get_jwt,
)
from models.database import db, User, Employee

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


# check if the app has been set up yet (any admin created)
@auth_bp.get("/setup-status")
def setup_status():
    has_admin = User.query.filter(
        User.role.in_(["super_admin", "admin"])
    ).first() is not None
    return jsonify({"needs_setup": not has_admin})


# first-time setup — creates the super admin account from the website
# this endpoint only works when there are no admins at all
@auth_bp.post("/setup")
def setup():
    has_admin = User.query.filter(
        User.role.in_(["super_admin", "admin"])
    ).first() is not None

    if has_admin:
        return jsonify({"error": "Setup already completed. Please log in."}), 403

    data     = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    email    = data.get("email", "").strip()
    password = data.get("password", "")

    if not username or not email or not password:
        return jsonify({"error": "Username, email and password are all required."}), 400
    if len(password) < 8:
        return jsonify({"error": "Password must be at least 8 characters."}), 400
    if len(username) < 3:
        return jsonify({"error": "Username must be at least 3 characters."}), 400

    admin = User(username=username, email=email, role="super_admin")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()

    token = create_access_token(
        identity=str(admin.id),
        additional_claims={"role": admin.role, "username": admin.username},
    )
    return jsonify({
        "message": "Admin account created. Welcome!",
        "access_token": token,
        "user": admin.to_dict(),
    }), 201


# login for both admins and employees
@auth_bp.post("/login")
def login():
    data     = request.get_json(silent=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    if not username or not password:
        return jsonify({"error": "Username and password are required."}), 400

    user = User.query.filter_by(username=username, is_active=True).first()
    if not user or not user.check_password(password):
        return jsonify({"error": "Wrong username or password."}), 401

    user.last_login = datetime.utcnow()
    db.session.commit()

    access_token  = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "username": user.username},
    )
    refresh_token = create_refresh_token(identity=str(user.id))

    return jsonify({
        "access_token":  access_token,
        "refresh_token": refresh_token,
        "user":          user.to_dict(),
    })


@auth_bp.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    user = User.query.get(get_jwt_identity())
    if not user or not user.is_active:
        return jsonify({"error": "Account not found or inactive."}), 401
    access_token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "username": user.username},
    )
    return jsonify({"access_token": access_token})


@auth_bp.post("/logout")
@jwt_required()
def logout():
    return jsonify({"message": "Logged out."})


@auth_bp.get("/me")
@jwt_required()
def me():
    user = User.query.get(get_jwt_identity())
    if not user:
        return jsonify({"error": "User not found."}), 404
    data = user.to_dict()
    # attach employee info if this is an employee account
    if user.employee:
        data["employee"] = user.employee.to_dict()
    return jsonify(data)


# admin creates a login account for an employee
@auth_bp.post("/create-employee-login")
@jwt_required()
def create_employee_login():
    current = User.query.get(get_jwt_identity())
    if not current or not current.is_admin:
        return jsonify({"error": "Only admins can create employee accounts."}), 403

    data        = request.get_json(silent=True) or {}
    employee_id = data.get("employee_id")   # the string like EMP001
    username    = data.get("username", "").strip()
    password    = data.get("password", "")

    if not employee_id or not username or not password:
        return jsonify({"error": "employee_id, username and password are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    emp = Employee.query.filter_by(employee_id=employee_id, is_active=True).first()
    if not emp:
        return jsonify({"error": f"Employee '{employee_id}' not found."}), 404
    if emp.user:
        return jsonify({"error": "This employee already has a login account."}), 409

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "Username already taken."}), 409

    user = User(
        username=username,
        email=emp.email,
        role="employee",
        employee_id=emp.id,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return jsonify({
        "message": f"Login created for {emp.name}.",
        "user": user.to_dict(),
    }), 201


# admin resets an employee's password
@auth_bp.post("/reset-password")
@jwt_required()
def reset_password():
    current = User.query.get(get_jwt_identity())
    if not current or not current.is_admin:
        return jsonify({"error": "Only admins can reset passwords."}), 403

    data        = request.get_json(silent=True) or {}
    username    = data.get("username", "").strip()
    new_password = data.get("new_password", "")

    if not username or not new_password:
        return jsonify({"error": "username and new_password are required."}), 400
    if len(new_password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    user = User.query.filter_by(username=username).first()
    if not user:
        return jsonify({"error": "User not found."}), 404

    user.set_password(new_password)
    db.session.commit()
    return jsonify({"message": f"Password reset for {username}."})


# employee changes their own password
@auth_bp.post("/change-password")
@jwt_required()
def change_password():
    user = User.query.get(get_jwt_identity())
    data     = request.get_json(silent=True) or {}
    old      = data.get("old_password", "")
    new      = data.get("new_password", "")

    if not user.check_password(old):
        return jsonify({"error": "Current password is incorrect."}), 400
    if len(new) < 6:
        return jsonify({"error": "New password must be at least 6 characters."}), 400

    user.set_password(new)
    db.session.commit()
    return jsonify({"message": "Password changed."})
