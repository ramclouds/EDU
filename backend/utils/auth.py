from sqlalchemy import event, func
import os
from flask import request, jsonify, g
from flask.views import MethodView
from flask_bcrypt import Bcrypt
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timedelta
from utils.security import hash_token
from utils.session import wants_token_in_body
import logging
import re

from utils.tenant_routing import TenantSession

bcrypt = Bcrypt()
# Every query goes to the active school's database (see utils/tenant_routing.py).
db = SQLAlchemy(session_options={"class_": TenantSession})

logger = logging.getLogger(__name__)

# Sliding session expiry for the opaque auth_token issued at login.
TOKEN_EXPIRY_HOURS = float(os.getenv("TOKEN_EXPIRY_HOURS", "12"))


# PRODUCTION READY ADMIN MODEL
class TwoFactorColumns:
    """Authenticator app (TOTP) settings for a user. Shared by every user type, so the same
    two-step sign-in works for admins, teachers, students and staff."""

    totp_secret = db.Column(db.String(4000))  # encrypted (see utils/totp.seal_secret)
    totp_enabled = db.Column(db.Boolean, nullable=False, default=False, server_default="0")
    totp_last_counter = db.Column(db.BigInteger)
    # When this sign-in began. A session also ends after SESSION_MAX_HOURS, however active it is.
    session_started_at = db.Column(db.DateTime)


class Admin(TwoFactorColumns, db.Model):
    __tablename__ = "admins"

    # ================= PRIMARY =================
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.String(50), unique=True, nullable=False, index=True)
    user_id = db.Column(db.String(50), unique=True, nullable=False, index=True)

    # ================= TENANCY =================
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True)

    # ================= PERSONAL =================
    first_name = db.Column(db.String(100), nullable=False)
    middle_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100), nullable=False)

    profile_image = db.Column(db.String(255))
    gender = db.Column(
        db.Enum("Male", "Female", "Other", name="admin_gender_enum"),
        nullable=True,
    )

    date_of_birth = db.Column(db.Date)

    blood_group = db.Column(
        db.Enum(
            "A+",
            "A-",
            "B+",
            "B-",
            "AB+",
            "AB-",
            "O+",
            "O-",
            name="admin_blood_group_enum",
        ),
        nullable=True,
    )

    # ================= CONTACT =================
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    mobile = db.Column(db.String(15), unique=True, index=True)
    alternate_mobile = db.Column(db.String(15))
    username = db.Column(db.String(50), unique=True, nullable=False, index=True)

    # ================= ADDRESS =================
    address = db.Column(db.String(4000))
    city = db.Column(db.String(100))
    state = db.Column(db.String(100))
    country = db.Column(db.String(100), default="India")
    pincode = db.Column(db.String(10))

    # ================= ROLE & ACCESS =================
    role = db.Column(
        db.Enum("admin", "super_admin", name="admin_role_enum"),
        default="admin",
        nullable=False,
    )

    admin_type = db.Column(
        db.Enum(
            "Super Admin",
            "Academic Admin",
            "Library Admin",
            "Accounts Admin",
            "Hostel Admin",
            "HR Admin",
            name="admin_type_enum",
        ),
        nullable=False,
    )
    designation = db.Column(db.String(100))
    department = db.Column(db.String(100))
    permissions = db.Column(db.String(4000))
    access_level = db.Column(db.String(50), default="Full Control")

    # ================= PROFESSIONAL =================
    qualification = db.Column(db.String(150))
    specialization = db.Column(db.String(100))
    experience_years = db.Column(db.Integer, default=0)

    # ================= EMPLOYMENT =================
    joining_date = db.Column(db.Date)

    employment_type = db.Column(
        db.Enum(
            "Full Time",
            "Part Time",
            "Contract",
            "Temporary",
            name="admin_employment_enum",
        ),
        default="Full Time",
    )
    shift = db.Column(db.String(50))
    salary = db.Column(db.Float)
    # ================= SCHOOL INFO =================
    school_name = db.Column(db.String(150))
    school_code = db.Column(db.String(50))
    board = db.Column(db.String(50))
    established_year = db.Column(db.String(10))
    # ================= SYSTEM CONTROL ================
    users_managed = db.Column(db.Integer, default=0)
    active_sessions = db.Column(db.Integer, default=0)
    modules_enabled = db.Column(db.String(255), default="All")
    # ================= FINANCE =================
    fee_access = db.Column(db.Boolean, default=True)
    discount_authority = db.Column(db.Boolean, default=False)
    revenue_view = db.Column(db.Boolean, default=True)
    # ================= SECURITY =================
    two_factor_enabled = db.Column(db.Boolean, default=False)
    login_alerts = db.Column(db.Boolean, default=True)
    last_login = db.Column(db.DateTime)
    last_password_change = db.Column(db.DateTime)
    # ================= ACTIVITY =================
    logins_30d = db.Column(db.Integer, default=0)
    actions_count = db.Column(db.Integer, default=0)
    last_action = db.Column(db.String(255))
    # ================= MEDICAL =================
    medical_condition = db.Column(db.String(4000))
    # ================= EMERGENCY =================
    emergency_name = db.Column(db.String(100))
    emergency_relation = db.Column(db.String(50))
    emergency_phone = db.Column(db.String(15))
    # ================= SYSTEM ================
    auth_token = db.Column(db.String(255))
    token_expires_at = db.Column(db.DateTime, nullable=True)
    password = db.Column(db.String(255), nullable=False)
    status = db.Column(
        db.Enum(
            "Active",
            "Inactive",
            "Suspended",
            name="admin_status_enum",
        ),
        default="Active",
        nullable=False,
    )

    is_deleted = db.Column(db.Boolean, default=False)
    created_by = db.Column(db.String(50))
    updated_by = db.Column(db.String(50))
    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    # ================= INDEXES =================
    __table_args__ = (
        db.Index("idx_admin_email", "email"),
        db.Index("idx_admin_username", "username"),
        db.Index("idx_admin_admin_id", "admin_id"),
        db.Index("idx_admin_status", "status"),
    )

    # ================= SERIALIZER =================
    def to_dict(self):
        return {
            "id": self.id,
            "admin_id": self.admin_id,
            "user_id": self.user_id,
            "first_name": self.first_name,
            "middle_name": self.middle_name,
            "last_name": self.last_name,
            "profile_image": self.profile_image,
            "email": self.email,
            "mobile": self.mobile,
            "username": self.username,
            "gender": self.gender,
            "date_of_birth": (
                self.date_of_birth.isoformat() if self.date_of_birth else None
            ),
            "blood_group": self.blood_group,
            "address": self.address,
            "city": self.city,
            "state": self.state,
            "country": self.country,
            "pincode": self.pincode,
            "role": self.role,
            "admin_type": self.admin_type,
            "designation": self.designation,
            "department": self.department,
            "qualification": self.qualification,
            "specialization": self.specialization,
            "experience_years": self.experience_years,
            "joining_date": (
                self.joining_date.isoformat() if self.joining_date else None
            ),
            "employment_type": self.employment_type,
            "shift": self.shift,
            "salary": self.salary,
            "school_name": self.school_name,
            "school_code": self.school_code,
            "board": self.board,
            "established_year": self.established_year,
            "users_managed": self.users_managed,
            "active_sessions": self.active_sessions,
            "modules_enabled": self.modules_enabled,
            "fee_access": self.fee_access,
            "discount_authority": self.discount_authority,
            "revenue_view": self.revenue_view,
            "two_factor_enabled": self.two_factor_enabled,
            "login_alerts": self.login_alerts,
            "last_login": (self.last_login.isoformat() if self.last_login else None),
            "logins_30d": self.logins_30d,
            "actions_count": self.actions_count,
            "last_action": self.last_action,
            "medical_condition": self.medical_condition,
            "emergency_name": self.emergency_name,
            "emergency_relation": self.emergency_relation,
            "emergency_phone": self.emergency_phone,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class Student(TwoFactorColumns, db.Model):
    __tablename__ = "students"
    profile_image = db.Column(db.String(255))
    # Set by the library: a student sees the Library section only when this is true.
    library_member = db.Column(db.Boolean, default=False)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.String(20), unique=True, nullable=False)

    # ================= TENANCY ================= (see Admin.school_id)
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True)

    first_name = db.Column(db.String(100), nullable=False)
    last_name = db.Column(db.String(100), nullable=False)
    middle_name = db.Column(db.String(100))
    email = db.Column(db.String(100))
    mobile = db.Column(db.String(15))

    # 👨‍👩‍👧 FAMILY
    father_name = db.Column(db.String(100))
    father_mobile = db.Column(db.String(15))
    father_email = db.Column(db.String(100))

    mother_name = db.Column(db.String(100))
    mother_mobile = db.Column(db.String(15))
    mother_email = db.Column(db.String(100))

    parent_name = db.Column(db.String(100))
    parent_mobile = db.Column(db.String(15))
    parent_email = db.Column(db.String(100))

    # 🚨 EMERGENCY
    emergency_contact_name = db.Column(db.String(100))
    emergency_contact_number = db.Column(db.String(15))
    emergency_contact_relation = db.Column(db.String(50))

    # 👤 PERSONAL
    gender = db.Column(db.Enum("Male", "Female", "Other"))
    date_of_birth = db.Column(db.Date)
    blood_group = db.Column(db.Enum("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"))

    address = db.Column(db.String(4000))

    # 🎓 ACADEMIC
    admission_date = db.Column(db.Date)
    previous_school = db.Column(db.String(150))

    # 🏥 MEDICAL
    medical_conditions = db.Column(db.String(4000))
    allergies = db.Column(db.String(4000))

    # ⚙️ SYSTEM
    role = db.Column(db.Enum("student", "teacher", "admin"), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    status = db.Column(db.Enum("Active", "Inactive"), default="Active")
    auth_token = db.Column(db.String(255))
    token_expires_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Teacher(TwoFactorColumns, db.Model):
    __tablename__ = "teachers"
    profile_image = db.Column(db.String(255))

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.String(50), unique=True, nullable=False)
    user_id = db.Column(db.Integer, nullable=False)

    # ================= TENANCY ================= (see Admin.school_id)
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True)

    # 👤 NAME
    first_name = db.Column(db.String(100))
    middle_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))

    # 📞 CONTACT
    email = db.Column(db.String(120), unique=True)
    mobile = db.Column(db.String(15), unique=True)

    # 👤 PERSONAL
    gender = db.Column(db.String(10))
    date_of_birth = db.Column(db.Date)
    blood_group = db.Column(db.String(5))

    # 📍 ADDRESS
    address = db.Column(db.String(4000))
    city = db.Column(db.String(50))
    state = db.Column(db.String(50))
    pincode = db.Column(db.String(10))

    # 💼 PROFESSIONAL
    designation = db.Column(db.String(100))

    # 🎓 ACADEMIC
    degree = db.Column(db.String(100))
    university = db.Column(db.String(150))
    experience_years = db.Column(db.Integer)
    specialization = db.Column(db.String(100))

    # 🏢 EMPLOYMENT
    joining_date = db.Column(db.Date)
    employment_type = db.Column(db.String(50))
    shift = db.Column(db.String(50))

    # 📊 PERFORMANCE
    total_classes_taken = db.Column(db.Integer, default=0)
    assignments_count = db.Column(db.Integer, default=0)
    rating = db.Column(db.Float, default=0)
    attendance_percentage = db.Column(db.Float, default=0)

    # 🩺 MEDICAL
    medical_condition = db.Column(db.String(4000))

    # 🚨 EMERGENCY
    emergency_name = db.Column(db.String(100))
    emergency_relation = db.Column(db.String(50))
    emergency_phone = db.Column(db.String(15))

    # ⚙️ SYSTEM
    username = db.Column(db.String(50), unique=True)
    auth_token = db.Column(db.String(255))
    token_expires_at = db.Column(db.DateTime, nullable=True)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum("teacher", "admin"), default="teacher")
    status = db.Column(db.String(20), default="Active")
    last_login = db.Column(db.DateTime)

    created_at = db.Column(db.DateTime)


# LOGIN CLASS
def _lookup(model, field, value, **extra):
    """Case-insensitive match. MySQL's collation did this implicitly; Oracle does not."""
    return model.query.filter(func.lower(getattr(model, field)) == value.strip().lower()).filter_by(**extra)


def _find_login_user(identifier, school_filter):
    """The user with this email/username in the school database now selected."""
    return (
        _lookup(Student, "email", identifier, **school_filter).first()
        or _lookup(Teacher, "email", identifier, **school_filter).first()
        or _lookup(Teacher, "username", identifier, **school_filter).first()
        or _lookup(Admin, "email", identifier, **school_filter).first()
        or _lookup(Admin, "username", identifier, **school_filter).first()
        or _lookup(NonTeachingStaff, "email", identifier, is_deleted=False, **school_filter
        ).first()
        or _lookup(NonTeachingStaff, "username", identifier, is_deleted=False, **school_filter
        ).first()
    )


class Login(MethodView):

    def post(self):
        from utils.rate_limit import login_guard
        return login_guard("login", self._post)

    def _post(self):
        try:
            data = request.get_json()
            if not data:
                return jsonify({"error": "Invalid JSON"}), 400

            identifier = data.get("identifier")  # email or username
            password = data.get("password")
            school_code = (data.get("school_code") or "").strip()

            if not identifier or not password:
                return jsonify({"error": "Email/Username and password required"}), 400

            # ================= SCHOOL RESOLUTION (multi-tenant) =================
            # The school registry lives in the platform DB, so look the school up
            # there first. Only then is the school's own database selected.
            from utils.platform import School
            from utils.tenant_routing import (
                activate_tenant,
                current_tenant_school_id,
                current_tenant_slug,
                list_login_schools,
                new_user_token,
                platform_scope,
                tenant_scope,
            )

            school = None
            school_pk = None
            if school_code:
                with platform_scope():
                    school = School.query.filter(func.lower(School.school_code) == school_code.strip().lower()).first()
                    if not school:
                        return jsonify({"error": "Invalid school code"}), 401
                    if school.refresh_status():
                        db.session.commit()
                    school_allowed = school.is_login_allowed()
                    school_pk, school_db = school.id, school.database_name
                    school_tid = school.tenant_id

                # Host already pinned a different school (e.g. apec.api.* with
                # school code of melair): refuse rather than mix tenants.
                pinned = current_tenant_school_id()
                if pinned is not None and pinned != school_pk:
                    return jsonify({"error": "Invalid school code"}), 401
                if pinned is None:
                    if not school_db or not school_tid:
                        return jsonify({"error": "This school is not fully set up yet"}), 503
                    activate_tenant(school_pk, school_db, school_tid)

                if not school_allowed:
                    return (
                        jsonify(
                            {
                                "error": (
                                    "This school's account is suspended or its "
                                    "trial/subscription has expired. Contact "
                                    "support to continue."
                                ),
                                "error_code": "SCHOOL_ACCESS_DENIED",
                            }
                        ),
                        403,
                    )
            # ---- common login page: no school code, no school address ----
            # Search the schools for this email/username with this password. Only a
            # school where both match is used, so nothing is revealed about others.
            if not school_code and current_tenant_school_id() is None:
                matches, blocked = [], False
                for candidate_school in list_login_schools():
                    with tenant_scope(candidate_school["database_name"]):
                        candidate = _find_login_user(identifier, {})
                        matched = bool(candidate) and bcrypt.check_password_hash(
                            candidate.password, password
                        )
                    if matched:
                        if candidate_school["allowed"]:
                            matches.append(candidate_school)
                        else:
                            blocked = True

                if len(matches) > 1:
                    return (
                        jsonify({
                            "error": (
                                "This login exists in more than one school. "
                                "Enter your school code to continue."
                            ),
                            "error_code": "MULTIPLE_SCHOOLS",
                            "schools": [
                                {"name": m["name"], "school_code": m["school_code"]}
                                for m in matches
                            ],
                        }),
                        409,
                    )
                if not matches:
                    if blocked:
                        return (
                            jsonify({
                                "error": (
                                    "This school's account is suspended or its "
                                    "trial/subscription has expired. Contact "
                                    "support to continue."
                                ),
                                "error_code": "SCHOOL_ACCESS_DENIED",
                            }),
                            403,
                        )
                    return jsonify({"error": "Invalid email/username or password"}), 401
                chosen = matches[0]
                activate_tenant(chosen["id"], chosen["database_name"], chosen["tenant_id"])

            if not current_tenant_slug():
                return jsonify({"error": "This school is not fully set up yet"}), 503

            # The school's database holds only its own users, so school_id is
            # redundant here. Kept as a filter for safety on shared tables.
            school_filter = {"school_id": school_pk} if school_pk else {}

            user = _find_login_user(identifier, school_filter)

            if not user:
                return jsonify({"error": "User not found"}), 401

            if not bcrypt.check_password_hash(user.password, password):
                return jsonify({"error": "Invalid password"}), 401

            if user.status != "Active":
                return jsonify({"error": "Account inactive"}), 403

            # Two-step sign-in: the password is correct, now the authenticator code must be too.
            # The code is checked before any token is issued.
            if getattr(user, "totp_enabled", False):
                from utils.totp import open_secret, verify
                from utils import secret_box

                otp = str(data.get("otp") or "").strip()
                if not otp:
                    return jsonify({
                        "requires_2fa": True,
                        "error_code": "TWO_FACTOR_REQUIRED",
                        "message": "Enter the 6-digit code from your authenticator app.",
                    }), 200
                try:
                    secret = open_secret(user.totp_secret)
                except secret_box.SecretKeyMissing as exc:
                    logger.error("Two-step sign-in cannot be checked: %s", exc)
                    return jsonify({"error": "Two-step sign-in is unavailable on this server. Contact support.",
                                    "error_code": "ENCRYPTION_KEY_MISSING"}), 503
                step = verify(secret, otp, last_counter=user.totp_last_counter)
                if step is None:
                    return jsonify({
                        "error": "That code is not right. Enter the newest code from your app.",
                        "error_code": "TWO_FACTOR_INVALID",
                        "requires_2fa": True,
                    }), 401
                user.totp_last_counter = step  # a code cannot be used twice
                db.session.commit()

            # Load effective RBAC access without changing the existing
            rbac_access = None
            dashboard_entry = None
            dashboard_rights = {"can_view": True, "can_write": True}

            try:
                from utils.rolePermissionManagement import (
                    build_user_access,
                    get_home_dashboard_for_user,
                    get_user_dashboard_access,
                )

                if isinstance(user, Admin):
                    rbac_user_type = "admin"

                elif isinstance(user, Teacher):
                    rbac_user_type = "teacher"

                elif isinstance(user, Student):
                    rbac_user_type = "student"

                elif isinstance(user, NonTeachingStaff):
                    rbac_user_type = "staff"

                else:
                    rbac_user_type = str(getattr(user, "role", "") or "").lower()

                rbac_access = build_user_access(rbac_user_type, user.id)

                # The dashboard a user with this role/admin_type is meant
                dashboard_entry = get_home_dashboard_for_user(user)
                dashboard_rights = get_user_dashboard_access(user, dashboard_entry)

            except Exception:
                logger.exception("Unable to load RBAC access during login")

            # ================= DASHBOARD ACCESS GATE =================
            if isinstance(user, Admin) and dashboard_entry is not None:
                if not dashboard_rights.get("can_view"):
                    return (
                        jsonify(
                            {
                                "error": (
                                    "Your account does not have access to the "
                                    f"{dashboard_entry['label']}. Please contact "
                                    "a Super Administrator to request access."
                                ),
                                "error_code": "DASHBOARD_ACCESS_DENIED",
                                "dashboard": dashboard_entry["route"],
                            }
                        ),
                        403,
                    )

            # Generate token only after the dashboard-access check passes,
            tenant_for_token = current_tenant_slug()
            if not tenant_for_token:
                # Never issue a token that is not tied to a school: later requests could not
                # find the school's database, and the user would be signed out again.
                return jsonify({
                    "error": "This account is not linked to a school. Ask your school administrator.",
                    "error_code": "ACCOUNT_NOT_LINKED",
                }), 403
            token = new_user_token(tenant_for_token)
            g.pending_session = ("school", token)
            user.auth_token = hash_token(token)
            from utils.session_policy import idle_deadline
            user.token_expires_at = idle_deadline(user)
            user.session_started_at = datetime.utcnow()
            db.session.commit()

            # Record the successful sign-in in the school's activity log.
            try:
                from utils.activity_audit import _name_of, _role_of
                from utils.Notifications import log_activity

                who = _name_of(user)
                role_label = _role_of(user)
                log_activity(
                    user_id=user.id,
                    role=role_label,
                    action="sign_in",
                    description=f"{who} ({role_label}) signed in.",
                )
            except Exception:
                logger.exception("Could not record the sign-in in the activity log")

            # Auto dashboard based on role and admin type
            if dashboard_entry is not None:
                dashboard = dashboard_entry["route"]

            elif user.role == "student":
                dashboard = "/student-dashboard"

            elif user.role == "teacher":
                dashboard = "/teacher-dashboard"

            elif (
                user.role == "super_admin"
                or getattr(user, "admin_type", None) == "Super Admin"
            ):
                dashboard = "/super-admin-dashboard"

            elif getattr(user, "admin_type", None) == "Hostel Admin":
                dashboard = "/hostel-admin-dashboard"

            elif getattr(user, "admin_type", None) == "Library Admin":
                dashboard = "/library-admin-dashboard"

            elif getattr(user, "admin_type", None) == "Accounts Admin":
                dashboard = "/accounts-admin-dashboard"
                
            elif getattr(user, "admin_type", None) == "Academic Admin":
                dashboard = "/academic-admin-dashboard"                

            elif getattr(user, "admin_type", None) == "HR Admin":
                dashboard = "/hr-admin-dashboard"

            elif user.role == "admin":
                dashboard = "/admin-dashboard"

            elif user.role == "staff":
                dashboard = "/staff-dashboard"

            else:
                dashboard = "/"

            try:
                from utils.rolePermissionManagement import (
                    list_dashboard_access_for_user,
                )

                dashboard_access = list_dashboard_access_for_user(user)
            except Exception:
                logger.exception("Unable to load dashboard access during login")
                dashboard_access = []

            try:
                from utils.school_branding import school_public
                from utils.tenant_routing import platform_school_snapshot
                school_info = school_public(platform_school_snapshot(getattr(user, "school_id", None)))
            except Exception:
                logger.exception("Unable to load school details during login")
                school_info = None

            return (
                jsonify(
                    {
                        **({"token": token} if wants_token_in_body() else {}),
                        "role": user.role,
                        "school": school_info,
                        "dashboard": dashboard,
                        "rbac": rbac_access,
                        "dashboard_access": dashboard_access,
                        "user": {
                            "id": user.id,
                            "first_name": getattr(user, "first_name", None),
                            "last_name": getattr(user, "last_name", None),
                            "profile_image": (
                                f"/api/profile-photo/{user.profile_image}"
                                if getattr(user, "profile_image", None) else None
                            ),
                            # Readable id shown in the browser address: ADM-..., STU..., etc.
                            "user_code": (
                                getattr(user, "admin_id", None)
                                or getattr(user, "student_id", None)
                                or getattr(user, "teacher_id", None)
                                or getattr(user, "staff_id", None)
                                or getattr(user, "user_id", None)
                            ),
                            "role": user.role,
                            "user_type": user.role,
                            "admin_type": getattr(user, "admin_type", None),
                            "permissions": getattr(user, "permissions", None),
                            "modules_enabled": getattr(user, "modules_enabled", None),
                            "fee_access": getattr(user, "fee_access", False),
                            "discount_authority": getattr(
                                user,
                                "discount_authority",
                                False,
                            ),
                            "revenue_view": getattr(user, "revenue_view", False),
                            "name": " ".join(
                                filter(
                                    None,
                                    [
                                        getattr(user, "first_name", ""),
                                        getattr(user, "middle_name", ""),
                                        getattr(user, "last_name", ""),
                                    ],
                                )
                            ),
                            "email": user.email,
                        },
                    }
                ),
                200,
            )

        except Exception as e:
            import traceback

            traceback.print_exc()
            return jsonify({"error": "Internal server error"}), 500


class Logout(MethodView):
    # Invalidates the caller's current session token server-side

    def post(self):
        from utils.auth_middleware import get_current_user

        user = get_current_user()
        if user is None:
            return jsonify({"error": "Unauthorized"}), 401

        try:
            user.auth_token = None
            user.token_expires_at = None
            db.session.commit()
            g.pending_clear = "school"
            return jsonify({"message": "Logged out"}), 200
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Logout failed")
            return jsonify({"error": "Unable to log out"}), 500


# NON-TEACHING STAFF MODEL
class NonTeachingStaff(TwoFactorColumns, db.Model):
    __tablename__ = "non_teaching_staff"

    # ================= PRIMARY =================
    id = db.Column(
        db.Integer,
        primary_key=True,
    )

    staff_id = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    # ================= TENANCY ================= (see Admin.school_id)
    school_id = db.Column(
        db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True
    )

    user_id = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    # ================= PERSONAL =================
    first_name = db.Column(
        db.String(100),
        nullable=False,
    )

    middle_name = db.Column(
        db.String(100),
        nullable=True,
    )

    last_name = db.Column(
        db.String(100),
        nullable=False,
    )

    profile_image = db.Column(
        db.String(255),
        nullable=True,
    )

    gender = db.Column(
        db.Enum(
            "Male",
            "Female",
            "Other",
            name="non_teaching_staff_gender_enum",
        ),
        nullable=True,
    )

    date_of_birth = db.Column(
        db.Date,
        nullable=True,
    )

    blood_group = db.Column(
        db.Enum(
            "A+",
            "A-",
            "B+",
            "B-",
            "AB+",
            "AB-",
            "O+",
            "O-",
            name="non_teaching_staff_blood_group_enum",
        ),
        nullable=True,
    )

    # ================= CONTACT =================
    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False,
        index=True,
    )

    mobile = db.Column(
        db.String(15),
        unique=True,
        nullable=True,
        index=True,
    )

    alternate_mobile = db.Column(
        db.String(15),
        nullable=True,
    )

    username = db.Column(
        db.String(50),
        unique=True,
        nullable=False,
        index=True,
    )

    # ================= ADDRESS =================
    address = db.Column(
        db.String(4000),
        nullable=True,
    )

    city = db.Column(
        db.String(100),
        nullable=True,
    )

    state = db.Column(
        db.String(100),
        nullable=True,
    )

    country = db.Column(
        db.String(100),
        nullable=False,
        default="India",
    )

    pincode = db.Column(
        db.String(10),
        nullable=True,
    )

    # ================= EMPLOYMENT =================
    department = db.Column(
        db.String(100),
        nullable=False,
        index=True,
    )

    designation = db.Column(
        db.String(100),
        nullable=False,
    )

    staff_type = db.Column(
        db.Enum(
            "Clerk",
            "Accountant",
            "Librarian",
            "Lab Assistant",
            "Receptionist",
            "Office Assistant",
            "Peon",
            "Security",
            "Driver",
            "Cleaner",
            "Maintenance",
            "Nurse",
            "Counsellor",
            "Other",
            name="non_teaching_staff_type_enum",
        ),
        nullable=False,
        default="Other",
        index=True,
    )

    qualification = db.Column(
        db.String(150),
        nullable=True,
    )

    specialization = db.Column(
        db.String(100),
        nullable=True,
    )

    experience_years = db.Column(
        db.Integer,
        nullable=False,
        default=0,
    )

    joining_date = db.Column(
        db.Date,
        nullable=True,
    )

    employment_type = db.Column(
        db.Enum(
            "Full Time",
            "Part Time",
            "Contract",
            "Temporary",
            name="non_teaching_staff_employment_enum",
        ),
        nullable=False,
        default="Full Time",
    )

    shift = db.Column(
        db.String(50),
        nullable=True,
    )

    salary = db.Column(
        db.Float,
        nullable=True,
    )

    # ================= MEDICAL =================
    medical_condition = db.Column(
        db.String(4000),
        nullable=True,
    )

    # ================= EMERGENCY =================
    emergency_name = db.Column(
        db.String(100),
        nullable=True,
    )

    emergency_relation = db.Column(
        db.String(50),
        nullable=True,
    )

    emergency_phone = db.Column(
        db.String(15),
        nullable=True,
    )

    # ================= AUTH =================
    role = db.Column(
        db.Enum(
            "staff",
            name="non_teaching_staff_role_enum",
        ),
        nullable=False,
        default="staff",
    )

    password = db.Column(
        db.String(255),
        nullable=False,
    )

    auth_token = db.Column(
        db.String(255),
        nullable=True,
    )
    token_expires_at = db.Column(db.DateTime, nullable=True)

    status = db.Column(
        db.Enum(
            "Active",
            "Inactive",
            "Suspended",
            name="non_teaching_staff_status_enum",
        ),
        nullable=False,
        default="Active",
        index=True,
    )

    last_login = db.Column(
        db.DateTime,
        nullable=True,
    )

    is_deleted = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        index=True,
    )

    created_by = db.Column(
        db.String(50),
        nullable=True,
    )

    updated_by = db.Column(
        db.String(50),
        nullable=True,
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    __table_args__ = (
        db.Index(
            "idx_non_teaching_staff_department_status",
            "department",
            "status",
        ),
        db.Index(
            "idx_non_teaching_staff_deleted",
            "is_deleted",
        ),
    )

    def to_dict(self):
        full_name = " ".join(
            filter(
                None,
                [
                    self.first_name,
                    self.middle_name,
                    self.last_name,
                ],
            )
        )

        return {
            "id": self.id,
            "staff_id": self.staff_id,
            "user_id": self.user_id,
            "name": full_name,
            "first_name": self.first_name,
            "middle_name": self.middle_name,
            "last_name": self.last_name,
            "profile_image": self.profile_image,
            "gender": self.gender,
            "date_of_birth": (
                self.date_of_birth.isoformat() if self.date_of_birth else None
            ),
            "blood_group": self.blood_group,
            "email": self.email,
            "mobile": self.mobile,
            "alternate_mobile": self.alternate_mobile,
            "username": self.username,
            "address": self.address,
            "city": self.city,
            "state": self.state,
            "country": self.country,
            "pincode": self.pincode,
            "department": self.department,
            "designation": self.designation,
            "staff_type": self.staff_type,
            "qualification": self.qualification,
            "specialization": self.specialization,
            "experience_years": self.experience_years,
            "joining_date": (
                self.joining_date.isoformat() if self.joining_date else None
            ),
            "employment_type": self.employment_type,
            "shift": self.shift,
            "salary": self.salary,
            "medical_condition": self.medical_condition,
            "emergency_name": self.emergency_name,
            "emergency_relation": self.emergency_relation,
            "emergency_phone": self.emergency_phone,
            "role": self.role,
            "status": self.status,
            "last_login": (self.last_login.isoformat() if self.last_login else None),
            "is_deleted": self.is_deleted,
            "created_at": (self.created_at.isoformat() if self.created_at else None),
            "updated_at": (self.updated_at.isoformat() if self.updated_at else None),
        }


# BUG FIX: auth_middleware.py and rolePermissionManagement.py both do
Staff = NonTeachingStaff


# AUTO ID GENERATORS
def generate_student_id():
    try:
        last_student = Student.query.order_by(Student.id.desc()).first()
        if not last_student or not last_student.student_id:
            return "STU1001"
        last_id = int(last_student.student_id.replace("STU", ""))
        return f"STU{last_id + 1}"
    except Exception as e:
        logger.error(f"Student ID generation failed: {e}")
        return f"STU{int(datetime.utcnow().timestamp())}"


def generate_user_id():
    try:
        last_student = Student.query.order_by(Student.id.desc()).first()
        if not last_student or not last_student.user_id:
            return "USR1001"
        last_id = int(last_student.user_id.replace("USR", ""))
        return f"USR{last_id + 1}"
    except Exception as e:
        logger.error(f"User ID generation failed: {e}")
        return f"USR{int(datetime.utcnow().timestamp())}"





# SIGNUP CLASS


# ----------------------------------------------------------------- blank values
# Forms send "" for an empty choice or date. MySQL ENUM and DATE columns reject "",
# so every write path is fixed once here: "" becomes NULL on these columns.
def _blank_to_null(mapper, connection, target):
    from sqlalchemy import Date, DateTime, Enum

    for column in mapper.columns:
        if isinstance(column.type, (Enum, Date, DateTime)):
            if getattr(target, column.key, None) == "":
                setattr(target, column.key, None)


for _model in (Admin, Student, Teacher, NonTeachingStaff):
    event.listen(_model, "before_insert", _blank_to_null)
    event.listen(_model, "before_update", _blank_to_null)
