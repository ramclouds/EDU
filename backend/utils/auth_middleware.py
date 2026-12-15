import logging
import os
from datetime import datetime, timedelta
from functools import wraps

from flask import jsonify, request

from utils.auth import TOKEN_EXPIRY_HOURS, Admin, Student, Teacher, db

SESSION_MAX_HOURS = float(os.getenv("SESSION_MAX_HOURS", "12"))
from utils.security import hash_token
from utils.session import SCHOOL_COOKIE, SCHOOL_CSRF_COOKIE, SCHOOL_CSRF_HEADER, bearer_token, csrf_passes

try:
    from utils.auth import Staff
except ImportError:
    Staff = None


def _extract_bearer_token():
    auth_header = str(request.headers.get("Authorization") or "").strip()

    if not auth_header:
        return None

    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()

    return auth_header


def _find_user_by_token(token):
    models = [Student, Teacher, Admin]

    if Staff is not None:
        models.append(Staff)

    for model in models:
        if not hasattr(model, "auth_token"):
            continue

        user = model.query.filter_by(auth_token=hash_token(token)).first()
        if user is not None:
            return user

    return None


logger = logging.getLogger(__name__)


def login_required(function):
    @wraps(function)
    def wrapper(*args, **kwargs):
        if request.method == "OPTIONS":
            return jsonify({"message": "OK"}), 200

        token = bearer_token()
        from_cookie = False
        if not token:
            token = request.cookies.get(SCHOOL_COOKIE)
            from_cookie = bool(token)
        if not token:
            return jsonify({"error": "Unauthorized - Token missing", "error_code": "SESSION_MISSING"}), 401

        try:
            user = _find_user_by_token(token)

            if user is None:
                return jsonify({"error": "Invalid token", "error_code": "SESSION_NOT_FOUND"}), 401

            expires_at = getattr(user, "token_expires_at", None)
            if expires_at is not None and datetime.utcnow() > expires_at:
                # Session expired — revoke it so the stale token can't be
                user.auth_token = None
                user.token_expires_at = None
                db.session.commit()
                return jsonify({"error": "You were signed out because you were inactive. Please sign in again.", "error_code": "SESSION_EXPIRED"}), 401

            # Absolute limit: however active the person is, a session ends after SESSION_MAX_HOURS.
            started = getattr(user, "session_started_at", None)
            if started is not None and datetime.utcnow() - started > timedelta(hours=SESSION_MAX_HOURS):
                user.auth_token = None
                user.token_expires_at = None
                user.session_started_at = None
                db.session.commit()
                return jsonify({
                    "error": "Your session reached its maximum length. Please sign in again.",
                    "error_code": "SESSION_MAX_LENGTH",
                }), 401

            if str(getattr(user, "status", "Active")).lower() != "active":
                return jsonify({"error": "Account inactive"}), 403

            # A browser session (cookie) must send the CSRF header with every change.
            if from_cookie and not csrf_passes(SCHOOL_CSRF_COOKIE, SCHOOL_CSRF_HEADER):
                return jsonify({"error": "Security check failed. Reload the page and try again.", "error_code": "CSRF"}), 403

            # Sliding expiry: any authenticated activity extends the
            if hasattr(user, "token_expires_at"):
                from utils.session_policy import idle_deadline
                user.token_expires_at = idle_deadline(user)
                db.session.commit()

            request.user = user
            request.auth_token = token

            if isinstance(user, Admin):
                request.user_type = "admin"
            elif isinstance(user, Teacher):
                request.user_type = "teacher"
            elif isinstance(user, Student):
                request.user_type = "student"
            elif Staff is not None and isinstance(user, Staff):
                request.user_type = "staff"
            else:
                request.user_type = None

        except Exception:
            # An internal fault (for example a database column that is missing for this school)
            # is a server error, not a sign-out. Reporting it as 401 made the app sign users out
            # again and again.
            db.session.rollback()
            logger.exception("Authentication check failed with an internal error")
            return jsonify({"error": "Unable to validate your session right now. Try again shortly.", "error_code": "AUTH_INTERNAL_ERROR"}), 500

        return function(*args, **kwargs)

    return wrapper


def get_current_user():
    return getattr(request, "user", None)


def get_current_user_type():
    return getattr(request, "user_type", None)
