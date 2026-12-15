"""
School admin management for the developer dashboard.

Every read and write goes to the school's own database (tenant_scope). The platform records
the audit entry. Allowed choice values (gender, admin type, status, and so on) are read from
the Admin model, so they always match the database.

Rules enforced here
  * Only an active developer can use these endpoints.
  * Email, username and mobile are unique within a school, ignoring case.
  * The last active super admin of a school cannot be deactivated or demoted.
  * Deactivating an admin signs them out at once. Passwords and tokens are never returned.
"""

import re
import uuid
from datetime import date, datetime
from functools import wraps

from flask import jsonify, request
from flask.views import MethodView
from sqlalchemy import func, or_

from utils.auth import Admin, bcrypt
from utils.platform import School, audit, db, developer_required
from utils.rolePermissionManagement import RBACRole, RBACUserRole
from utils.tenant_routing import tenant_scope

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
MIN_PASSWORD_LENGTH = 12

# Free-text fields the developer can edit, with their maximum lengths (matches the model).
TEXT_FIELDS = {
    "first_name": 100, "middle_name": 100, "last_name": 100,
    "mobile": 15, "alternate_mobile": 15,
    "designation": 100, "department": 100,
    "qualification": 150, "specialization": 100,
    "shift": 50, "address": 4000, "city": 100, "state": 100, "country": 100, "pincode": 10,
}
ENUM_FIELDS = ("gender", "blood_group", "admin_type", "employment_type", "role", "status")
DATE_FIELDS = ("date_of_birth", "joining_date")
REQUIRED_CREATE_FIELDS = ("first_name", "last_name", "email", "username", "admin_type")


# ----------------------------------------------------------------- helpers
def _enum_values(column_name):
    """Allowed values for an enum column, read from the model."""
    column = Admin.__table__.c[column_name]
    return tuple(getattr(column.type, "enums", ()) or ())


def _school_or_error(school_id):
    school = db.session.get(School, school_id)
    if school is None:
        return None, (jsonify({"error": "School not found.", "error_code": "NOT_FOUND"}), 404)
    if school.is_archived:
        return None, (jsonify({"error": "This school is archived.", "error_code": "ARCHIVED"}), 409)
    if not school.database_name:
        return None, (jsonify({"error": "This school has no database yet."}), 503)
    return school, None


def _iso_date(value):
    return value.isoformat() if value else None


def _parse_date(value, field):
    if value in (None, ""):
        return None, None
    try:
        return date.fromisoformat(str(value)), None
    except ValueError:
        return None, f"{field.replace('_', ' ').capitalize()} must be a date like 2001-08-31."


def _check_password(password):
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return "Password must contain at least one letter and one number."
    return None


def _assigned_roles(admin):
    rows = (
        db.session.query(RBACRole.id, RBACRole.name, RBACRole.code)
        .join(RBACUserRole, RBACUserRole.role_id == RBACRole.id)
        .filter(RBACUserRole.user_type == "admin", RBACUserRole.user_id == admin.id)
        .order_by(RBACRole.name)
        .all()
    )
    return [{"id": r.id, "name": r.name, "code": r.code} for r in rows]


def profile_dict(admin):
    """The full admin profile. Never includes passwords, tokens or TOTP secrets."""
    return {
        "id": admin.id,
        "admin_id": admin.admin_id,
        "user_id": admin.user_id,
        "first_name": admin.first_name,
        "middle_name": admin.middle_name or "",
        "last_name": admin.last_name,
        "name": " ".join(p for p in [admin.first_name, admin.middle_name, admin.last_name] if p),
        "email": admin.email,
        "username": admin.username,
        "mobile": admin.mobile or "",
        "alternate_mobile": admin.alternate_mobile or "",
        "gender": admin.gender,
        "date_of_birth": _iso_date(admin.date_of_birth),
        "blood_group": admin.blood_group,
        "role": admin.role,
        "admin_type": admin.admin_type,
        "designation": admin.designation or "",
        "department": admin.department or "",
        "qualification": admin.qualification or "",
        "specialization": admin.specialization or "",
        "experience_years": admin.experience_years,
        "joining_date": _iso_date(admin.joining_date),
        "employment_type": admin.employment_type,
        "shift": admin.shift or "",
        "address": admin.address or "",
        "city": admin.city or "",
        "state": admin.state or "",
        "country": admin.country or "",
        "pincode": admin.pincode or "",
        "status": admin.status,
        "two_factor_enabled": bool(admin.two_factor_enabled),
        "last_login": admin.last_login.isoformat() if admin.last_login else None,
        "created_at": admin.created_at.isoformat() if getattr(admin, "created_at", None) else None,
        "roles": _assigned_roles(admin),
    }


def _find_clash(email, username, mobile, exclude_id=None):
    """Returns the field that already exists in this school, or None."""
    conditions = [func.lower(Admin.email) == email.lower(), func.lower(Admin.username) == username.lower()]
    if mobile:
        conditions.append(Admin.mobile == mobile)
    query = Admin.query.filter(or_(*conditions))
    if exclude_id is not None:
        query = query.filter(Admin.id != exclude_id)
    clash = query.first()
    if clash is None:
        return None
    if clash.email.lower() == email.lower():
        return "email"
    if clash.username.lower() == username.lower():
        return "username"
    return "mobile"


def _apply_profile(admin, data):
    """Copy allowed fields from the request onto the admin. Returns (changed_names, error)."""
    changed = []
    for field, max_length in TEXT_FIELDS.items():
        if field not in data:
            continue
        value = (data.get(field) or "").strip() or None
        if value and len(value) > max_length:
            return None, f"{field.replace('_', ' ').capitalize()} must be {max_length} characters or fewer."
        if field == "first_name" and not value:
            return None, "First name is required."
        if field == "last_name" and not value:
            return None, "Last name is required."
        if getattr(admin, field) != value:
            setattr(admin, field, value)
            changed.append(field)

    for field in DATE_FIELDS:
        if field not in data:
            continue
        value, error = _parse_date(data.get(field), field)
        if error:
            return None, error
        if getattr(admin, field) != value:
            setattr(admin, field, value)
            changed.append(field)

    if "experience_years" in data:
        try:
            years = int(data.get("experience_years") or 0)
        except (TypeError, ValueError):
            return None, "Experience must be a whole number of years."
        if not 0 <= years <= 80:
            return None, "Experience must be between 0 and 80 years."
        if admin.experience_years != years:
            admin.experience_years = years
            changed.append("experience_years")

    for field in ENUM_FIELDS:
        if field not in data or field in ("role", "status"):
            continue
        value = (data.get(field) or "").strip() or None
        allowed = _enum_values(field)
        if value is not None and value not in allowed:
            return None, f"{field.replace('_', ' ').capitalize()} must be one of: {', '.join(allowed)}."
        if getattr(admin, field) != value:
            setattr(admin, field, value)
            changed.append(field)
    return changed, None


# ----------------------------------------------------------------- API
class SchoolRolesAPI(MethodView):
    """Roles that can be given to this school's admins."""

    @developer_required
    def get(self, school_id):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        with tenant_scope(school.database_name):
            roles = RBACRole.query.order_by(RBACRole.name).all()
            payload = [{"id": r.id, "name": r.name, "code": r.code, "description": r.description or ""}
                       for r in roles]
        return jsonify(payload), 200


class SchoolAdminListAPI(MethodView):
    @developer_required
    def get(self, school_id):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        search = (request.args.get("q") or "").strip().lower()
        with tenant_scope(school.database_name):
            query = Admin.query.filter_by(school_id=school_pk, is_deleted=False)
            if search:
                like = f"%{search}%"
                query = query.filter(or_(
                    func.lower(Admin.first_name).like(like),
                    func.lower(Admin.last_name).like(like),
                    func.lower(Admin.email).like(like),
                    func.lower(Admin.username).like(like),
                ))
            admins = query.order_by(Admin.first_name).all()
            rows = [{
                "id": a.id,
                "admin_id": a.admin_id,
                "name": " ".join(p for p in [a.first_name, a.last_name] if p),
                "email": a.email,
                "username": a.username,
                "admin_type": a.admin_type,
                "role": a.role,
                "status": a.status,
            } for a in admins]
        return jsonify(rows), 200

    @developer_required
    def post(self, school_id):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        data = request.get_json(silent=True) or {}
        for field in REQUIRED_CREATE_FIELDS:
            if not (data.get(field) or "").strip():
                return jsonify({"error": f"{field.replace('_', ' ').capitalize()} is required."}), 400

        email = data["email"].strip().lower()
        username = data["username"].strip()
        mobile = (data.get("mobile") or "").strip() or None
        if not EMAIL_RE.match(email) or len(email) > 120:
            return jsonify({"error": "Enter a valid email address."}), 400
        if not USERNAME_RE.match(username):
            return jsonify({"error": "Username must be 3-50 characters: letters, numbers, dot, dash or underscore."}), 400
        error = _check_password(data.get("password") or "")
        if error:
            return jsonify({"error": error}), 400

        role = (data.get("role") or "admin").strip()
        status = (data.get("status") or "Active").strip()
        if role not in _enum_values("role"):
            return jsonify({"error": f"Role must be one of: {', '.join(_enum_values('role'))}."}), 400
        if status not in _enum_values("status"):
            return jsonify({"error": f"Status must be one of: {', '.join(_enum_values('status'))}."}), 400
        if (data.get("admin_type") or "") not in _enum_values("admin_type"):
            return jsonify({"error": f"Admin type must be one of: {', '.join(_enum_values('admin_type'))}."}), 400

        role_ids = data.get("role_ids") or []
        if not isinstance(role_ids, list):
            return jsonify({"error": "role_ids must be a list."}), 400

        database_name, school_pk, school_code = school.database_name, school.id, school.school_code
        with tenant_scope(database_name):
            clash = _find_clash(email, username, mobile)
            if clash:
                return jsonify({"error": f"Another admin in this school already uses this {clash}."}), 409
            valid_roles = {r.id for r in RBACRole.query.filter(RBACRole.id.in_(role_ids)).all()} if role_ids else set()
            if len(valid_roles) != len(set(role_ids)):
                return jsonify({"error": "One or more roles do not exist in this school."}), 400

            joining, date_error = _parse_date(data.get("joining_date"), "joining_date")
            if date_error:
                return jsonify({"error": date_error}), 400

            number = Admin.query.count() + 1
            admin_id = f"ADM-{school_code}-{number:03d}"
            while Admin.query.filter_by(admin_id=admin_id).first() is not None:
                number += 1
                admin_id = f"ADM-{school_code}-{number:03d}"

            admin = Admin(
                admin_id=admin_id,
                user_id=uuid.uuid4().hex[:8],
                school_id=school_pk,
                first_name=data["first_name"].strip(),
                middle_name=(data.get("middle_name") or "").strip() or None,
                last_name=data["last_name"].strip(),
                email=email,
                username=username,
                mobile=mobile,
                password=bcrypt.generate_password_hash(data["password"]).decode("utf-8"),
                role=role,
                admin_type=data["admin_type"],
                status=status,
                designation=(data.get("designation") or "").strip() or None,
                department=(data.get("department") or "").strip() or None,
                joining_date=joining,
            )
            db.session.add(admin)
            db.session.flush()
            for role_id in valid_roles:
                db.session.add(RBACUserRole(
                    user_type="admin", user_id=admin.id, role_id=role_id,
                    assigned_by=request.developer_username,
                ))
            db.session.commit()
            payload = profile_dict(admin)
        audit("school_admin.created", school=school, detail=f"{username} ({data['admin_type']})")
        return jsonify(payload), 201


class SchoolAdminDetailAPI(MethodView):
    @developer_required
    def get(self, school_id, admin_pk):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        with tenant_scope(school.database_name):
            admin = Admin.query.filter_by(id=admin_pk, school_id=school_pk, is_deleted=False).first()
            if admin is None:
                return jsonify({"error": "Admin not found in this school.", "error_code": "NOT_FOUND"}), 404
            return jsonify(profile_dict(admin)), 200

    @developer_required
    def put(self, school_id, admin_pk):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        data = request.get_json(silent=True) or {}
        with tenant_scope(school.database_name):
            admin = Admin.query.filter_by(id=admin_pk, school_id=school_pk, is_deleted=False).first()
            if admin is None:
                return jsonify({"error": "Admin not found in this school.", "error_code": "NOT_FOUND"}), 404

            if "email" in data or "username" in data or "mobile" in data:
                email = (data.get("email") or admin.email).strip().lower()
                username = (data.get("username") or admin.username).strip()
                mobile = ((data.get("mobile") or "").strip() or None) if "mobile" in data else admin.mobile
                if not EMAIL_RE.match(email):
                    return jsonify({"error": "Enter a valid email address."}), 400
                if not USERNAME_RE.match(username):
                    return jsonify({"error": "Username must be 3-50 characters: letters, numbers, dot, dash or underscore."}), 400
                clash = _find_clash(email, username, mobile, exclude_id=admin.id)
                if clash:
                    return jsonify({"error": f"Another admin in this school already uses this {clash}."}), 409
                admin.email, admin.username, admin.mobile = email, username, mobile

            changed, error = _apply_profile(admin, data)
            if error:
                return jsonify({"error": error}), 400
            changed += [f for f in ("email", "username") if f in data]
            db.session.commit()
            payload = profile_dict(admin)
        if changed:
            audit("school_admin.updated", school=school, detail=f"{payload['username']}: {', '.join(changed)}")
        return jsonify(payload), 200


class SchoolAdminStatusAPI(MethodView):
    @developer_required
    def post(self, school_id, admin_pk):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        status = (request.get_json(silent=True) or {}).get("status") or ""
        if status not in _enum_values("status"):
            return jsonify({"error": f"Status must be one of: {', '.join(_enum_values('status'))}."}), 400
        with tenant_scope(school.database_name):
            admin = Admin.query.filter_by(id=admin_pk, school_id=school_pk, is_deleted=False).first()
            if admin is None:
                return jsonify({"error": "Admin not found in this school.", "error_code": "NOT_FOUND"}), 404
            if admin.status == status:
                return jsonify(profile_dict(admin)), 200
            if status != "Active" and admin.role == "super_admin":
                others = Admin.query.filter(
                    Admin.school_id == school_pk, Admin.role == "super_admin",
                    Admin.status == "Active", Admin.is_deleted == False, Admin.id != admin.id,  # noqa: E712
                ).count()
                if others == 0:
                    return jsonify({
                        "error": "This is the last active super admin of the school. Make another admin super admin first.",
                        "error_code": "LAST_SUPER_ADMIN",
                    }), 409
            admin.status = status
            if status != "Active":
                admin.auth_token = None
                admin.token_expires_at = None
            db.session.commit()
            username = admin.username
            payload = profile_dict(admin)
        audit("school_admin.status_changed", school=school, detail=f"{username}: {status}")
        return jsonify(payload), 200


class SchoolAdminRolesAPI(MethodView):
    @developer_required
    def put(self, school_id, admin_pk):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        role_ids = (request.get_json(silent=True) or {}).get("role_ids")
        if not isinstance(role_ids, list):
            return jsonify({"error": "role_ids must be a list."}), 400
        with tenant_scope(school.database_name):
            admin = Admin.query.filter_by(id=admin_pk, school_id=school_pk, is_deleted=False).first()
            if admin is None:
                return jsonify({"error": "Admin not found in this school.", "error_code": "NOT_FOUND"}), 404
            valid = {r.id for r in RBACRole.query.filter(RBACRole.id.in_(role_ids)).all()} if role_ids else set()
            if len(valid) != len(set(role_ids)):
                return jsonify({"error": "One or more roles do not exist in this school."}), 400
            RBACUserRole.query.filter_by(user_type="admin", user_id=admin.id).delete()
            for role_id in valid:
                db.session.add(RBACUserRole(
                    user_type="admin", user_id=admin.id, role_id=role_id,
                    assigned_by=request.developer_username,
                ))
            db.session.commit()
            username = admin.username
            payload = profile_dict(admin)
        audit("school_admin.roles_changed", school=school, detail=f"{username}: {len(valid)} role(s)")
        return jsonify(payload), 200


class SchoolAdminPasswordAPI(MethodView):
    @developer_required
    def post(self, school_id, admin_pk):
        school, failure = _school_or_error(school_id)
        if failure:
            return failure
        school_pk = school.id
        password = (request.get_json(silent=True) or {}).get("password") or ""
        error = _check_password(password)
        if error:
            return jsonify({"error": error}), 400
        with tenant_scope(school.database_name):
            admin = Admin.query.filter_by(id=admin_pk, school_id=school_pk, is_deleted=False).first()
            if admin is None:
                return jsonify({"error": "Admin not found in this school.", "error_code": "NOT_FOUND"}), 404
            admin.password = bcrypt.generate_password_hash(password).decode("utf-8")
            admin.auth_token = None
            admin.token_expires_at = None
            db.session.commit()
            username = admin.username
        audit("school_admin.password_reset", school=school, detail=f"{username}: password reset")
        return jsonify({"ok": True, "message": "Password updated. The admin has been signed out."}), 200


def register_school_admin_routes(app):
    base = "/api/developer/schools/<int:school_id>"
    app.add_url_rule(f"{base}/roles", view_func=SchoolRolesAPI.as_view("school_admin_roles"),
                     methods=["GET"])
    app.add_url_rule(f"{base}/admins", view_func=SchoolAdminListAPI.as_view("school_admin_list"),
                     methods=["GET", "POST"])
    app.add_url_rule(f"{base}/admins/<int:admin_pk>",
                     view_func=SchoolAdminDetailAPI.as_view("school_admin_detail"), methods=["GET", "PUT"])
    app.add_url_rule(f"{base}/admins/<int:admin_pk>/status",
                     view_func=SchoolAdminStatusAPI.as_view("school_admin_status"), methods=["POST"])
    app.add_url_rule(f"{base}/admins/<int:admin_pk>/roles",
                     view_func=SchoolAdminRolesAPI.as_view("school_admin_roles_set"), methods=["PUT"])
    app.add_url_rule(f"{base}/admins/<int:admin_pk>/reset-password",
                     view_func=SchoolAdminPasswordAPI.as_view("school_admin_password"), methods=["POST"])
