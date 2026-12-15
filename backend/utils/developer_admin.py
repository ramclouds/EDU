"""
Developer management for the platform dashboard.

Roles
  owner      manages every developer, changes roles, deactivates accounts, resets passwords
  developer  signs in and manages their own profile (see /api/developer/me/profile)

Rules enforced here
  * Only an active owner can use these endpoints.
  * Nobody can change their own role or status (prevents accidental lock-out).
  * The last active owner can never be demoted or deactivated.
  * Usernames and emails are unique, compared case-insensitively.
  * Every change is written to the developer audit log. Passwords never are.
"""

import logging
import os
import re
from datetime import datetime
from functools import wraps

from flask import jsonify, request
from flask.views import MethodView
from sqlalchemy import func, or_

from utils.auth import bcrypt
from utils.platform import Developer, audit, db, developer_required

logger = logging.getLogger(__name__)

ROLES = ("owner", "developer")
STATUSES = {"active": "Active", "inactive": "Inactive"}
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,50}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 12


# ----------------------------------------------------------------- helpers
def role_of(developer):
    # Rows created before roles existed have no role; they are developers.
    return developer.role or "developer"


def owner_required(view_func):
    @developer_required
    @wraps(view_func)
    def guarded(*args, **kwargs):
        if role_of(request.developer) != "owner":
            return jsonify({"error": "Only a platform owner can do this.", "error_code": "OWNER_REQUIRED"}), 403
        return view_func(*args, **kwargs)

    return guarded


def profile_dict(dev):
    """Everything an owner needs to view a developer. Never includes passwords or tokens."""
    return {
        "id": dev.id,
        "developer_id": dev.developer_id,
        "first_name": dev.first_name,
        "last_name": dev.last_name or "",
        "name": f"{dev.first_name} {dev.last_name or ''}".strip(),
        "email": dev.email,
        "username": dev.username,
        "role": role_of(dev),
        "status": dev.status,
        "totp_enabled": bool(dev.totp_enabled),
        "created_at": dev.created_at.isoformat() if dev.created_at else None,
    }


def _text(data, key, max_length, required=False):
    value = (data.get(key) or "").strip()
    if required and not value:
        return None, f"{key.replace('_', ' ').capitalize()} is required."
    if len(value) > max_length:
        return None, f"{key.replace('_', ' ').capitalize()} must be {max_length} characters or fewer."
    return value, None


def _validate_identity(data, exclude_id=None):
    """Returns (clean_fields, error_message). Checks format and uniqueness."""
    first_name, error = _text(data, "first_name", 100, required=True)
    if error:
        return None, error
    last_name, error = _text(data, "last_name", 100)
    if error:
        return None, error
    email = (data.get("email") or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 120:
        return None, "Enter a valid email address."
    username = (data.get("username") or "").strip()
    if not USERNAME_RE.match(username):
        return None, "Username must be 3-50 characters: letters, numbers, dot, dash or underscore."

    clash = Developer.query.filter(
        or_(func.lower(Developer.email) == email, func.lower(Developer.username) == username.lower())
    )
    if exclude_id is not None:
        clash = clash.filter(Developer.id != exclude_id)
    if clash.first() is not None:
        return None, "Another developer already uses this email or username."
    return {
        "first_name": first_name,
        "last_name": last_name or None,
        "email": email,
        "username": username,
    }, None


def _check_password(password):
    if len(password or "") < MIN_PASSWORD_LENGTH:
        return f"Password must be at least {MIN_PASSWORD_LENGTH} characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return "Password must contain at least one letter and one number."
    return None


def _active_owner_count(exclude_id=None):
    query = Developer.query.filter(Developer.role == "owner", Developer.status == "Active")
    if exclude_id is not None:
        query = query.filter(Developer.id != exclude_id)
    return query.count()


def _new_developer_id():
    number = Developer.query.count() + 1
    while Developer.query.filter_by(developer_id=f"DEV-{number:03d}").first() is not None:
        number += 1
    return f"DEV-{number:03d}"


def _get_or_404(dev_id):
    dev = db.session.get(Developer, dev_id)
    if dev is None:
        return None, (jsonify({"error": "Developer not found.", "error_code": "NOT_FOUND"}), 404)
    return dev, None


# ----------------------------------------------------------------- startup: make sure an owner exists
def ensure_owner_exists():
    """Create the role column if it is missing, then make sure at least one owner is active.

    Owners come from DEVELOPER_OWNERS (comma-separated usernames). If none is active, the
    oldest developer account is promoted, so the platform can never be left without an owner.
    """
    from utils.database import sync_missing_columns

    sync_missing_columns(db.engine, [Developer.__table__])

    if Developer.query.filter_by(role="owner", status="Active").first() is not None:
        return
    names = [n.strip().lower() for n in (os.getenv("DEVELOPER_OWNERS") or "").split(",") if n.strip()]
    promoted = []
    if names:
        for dev in Developer.query.filter(func.lower(Developer.username).in_(names)).all():
            dev.role = "owner"
            dev.status = "Active"
            promoted.append(dev.username)
    if not promoted:
        oldest = Developer.query.order_by(Developer.id).first()
        if oldest is not None:
            oldest.role = "owner"
            oldest.status = "Active"
            promoted.append(oldest.username)
    db.session.commit()
    if promoted:
        logger.warning("No active platform owner; promoted: %s", ", ".join(promoted))


# ----------------------------------------------------------------- API
class DeveloperListAPI(MethodView):
    @owner_required
    def get(self):
        search = (request.args.get("q") or "").strip().lower()
        query = Developer.query
        if search:
            like = f"%{search}%"
            query = query.filter(or_(
                func.lower(Developer.username).like(like),
                func.lower(Developer.email).like(like),
                func.lower(Developer.first_name).like(like),
            ))
        developers = query.order_by(Developer.id).all()
        return jsonify([profile_dict(d) for d in developers]), 200

    @owner_required
    def post(self):
        data = request.get_json(silent=True) or {}
        role = (data.get("role") or "developer").strip().lower()
        if role not in ROLES:
            return jsonify({"error": "Role must be owner or developer."}), 400
        fields, error = _validate_identity(data)
        if error:
            return jsonify({"error": error}), 400
        password = data.get("password") or ""
        error = _check_password(password)
        if error:
            return jsonify({"error": error}), 400

        dev = Developer(
            developer_id=_new_developer_id(),
            password=bcrypt.generate_password_hash(password).decode("utf-8"),
            role=role,
            status="Active",
            created_at=datetime.utcnow(),
            **fields,
        )
        db.session.add(dev)
        db.session.commit()
        audit("developer.created", detail=f"created {dev.username} as {role}")
        return jsonify(profile_dict(dev)), 201


class DeveloperAPI(MethodView):
    @owner_required
    def get(self, dev_id):
        dev, failure = _get_or_404(dev_id)
        if failure:
            return failure
        return jsonify(profile_dict(dev)), 200

    @owner_required
    def put(self, dev_id):
        dev, failure = _get_or_404(dev_id)
        if failure:
            return failure
        data = request.get_json(silent=True) or {}
        fields, error = _validate_identity(data, exclude_id=dev.id)
        if error:
            return jsonify({"error": error}), 400
        changed = [k for k, v in fields.items() if getattr(dev, k) != v]
        for key, value in fields.items():
            setattr(dev, key, value)
        db.session.commit()
        if changed:
            audit("developer.updated", detail=f"{dev.username}: {', '.join(changed)}")
        return jsonify(profile_dict(dev)), 200


class DeveloperRoleAPI(MethodView):
    @owner_required
    def post(self, dev_id):
        dev, failure = _get_or_404(dev_id)
        if failure:
            return failure
        if dev.id == request.developer.id:
            return jsonify({"error": "You cannot change your own role.", "error_code": "SELF_ACTION"}), 409
        role = ((request.get_json(silent=True) or {}).get("role") or "").strip().lower()
        if role not in ROLES:
            return jsonify({"error": "Role must be owner or developer."}), 400
        if role_of(dev) == role:
            return jsonify(profile_dict(dev)), 200
        if role == "developer" and dev.status == "Active" and _active_owner_count(exclude_id=dev.id) == 0:
            return jsonify({
                "error": "This is the last active owner. Make another developer owner first.",
                "error_code": "LAST_OWNER",
            }), 409
        previous = role_of(dev)
        dev.role = role
        db.session.commit()
        audit("developer.role_changed", detail=f"{dev.username}: {previous} -> {role}")
        return jsonify(profile_dict(dev)), 200


class DeveloperStatusAPI(MethodView):
    @owner_required
    def post(self, dev_id):
        dev, failure = _get_or_404(dev_id)
        if failure:
            return failure
        if dev.id == request.developer.id:
            return jsonify({"error": "You cannot deactivate your own account.", "error_code": "SELF_ACTION"}), 409
        status = STATUSES.get(((request.get_json(silent=True) or {}).get("status") or "").strip().lower())
        if status is None:
            return jsonify({"error": "Status must be active or inactive."}), 400
        if dev.status == status:
            return jsonify(profile_dict(dev)), 200
        if status == "Inactive" and role_of(dev) == "owner" and _active_owner_count(exclude_id=dev.id) == 0:
            return jsonify({
                "error": "This is the last active owner. Make another developer owner first.",
                "error_code": "LAST_OWNER",
            }), 409
        dev.status = status
        if status == "Inactive":
            # Sign the developer out everywhere right away.
            dev.auth_token = None
            dev.token_expires_at = None
            dev.session_started_at = None
        db.session.commit()
        audit("developer.status_changed", detail=f"{dev.username}: {status}")
        return jsonify(profile_dict(dev)), 200


class DeveloperPasswordResetAPI(MethodView):
    @owner_required
    def post(self, dev_id):
        dev, failure = _get_or_404(dev_id)
        if failure:
            return failure
        password = (request.get_json(silent=True) or {}).get("password") or ""
        error = _check_password(password)
        if error:
            return jsonify({"error": error}), 400
        dev.password = bcrypt.generate_password_hash(password).decode("utf-8")
        # The old sign-in is ended, so the new password is the only way back in.
        dev.auth_token = None
        dev.token_expires_at = None
        dev.session_started_at = None
        db.session.commit()
        audit("developer.password_reset", detail=f"{dev.username}: password reset by owner")
        return jsonify({"ok": True, "message": "Password updated. The developer has been signed out."}), 200


def register_developer_admin_routes(app):
    base = "/api/developer/developers"
    app.add_url_rule(base, view_func=DeveloperListAPI.as_view("developer_admin_list"),
                     methods=["GET", "POST"])
    app.add_url_rule(f"{base}/<int:dev_id>", view_func=DeveloperAPI.as_view("developer_admin_one"),
                     methods=["GET", "PUT"])
    app.add_url_rule(f"{base}/<int:dev_id>/role", view_func=DeveloperRoleAPI.as_view("developer_admin_role"),
                     methods=["POST"])
    app.add_url_rule(f"{base}/<int:dev_id>/status", view_func=DeveloperStatusAPI.as_view("developer_admin_status"),
                     methods=["POST"])
    app.add_url_rule(f"{base}/<int:dev_id>/reset-password",
                     view_func=DeveloperPasswordResetAPI.as_view("developer_admin_password"), methods=["POST"])
