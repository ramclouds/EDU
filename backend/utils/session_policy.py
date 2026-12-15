"""Idle sign-out for school users, set per role and per dashboard.

A role has a default idle time. Each dashboard the role can access can have its own time, and
blank means the role's default. A user is signed out after the LOWEST of those times across every
dashboard they can access, from every role they hold. With no setting at all, SESSION_IDLE_MINUTES
applies (default 30). Every request and every dashboard heartbeat renews the window.
"""
import os
from datetime import datetime, timedelta

from flask import jsonify, request
from flask.views import MethodView

DEFAULT_IDLE_MINUTES = int(os.getenv("SESSION_IDLE_MINUTES", "30"))
MIN_IDLE_MINUTES = 5
MAX_IDLE_MINUTES = 480
WARNING_SECONDS = 60  # the dashboard warns this long before signing the user out

_USER_TYPES = {"Admin": "admin", "Teacher": "teacher", "Student": "student", "NonTeachingStaff": "staff"}


def parse_session_timeout(value):
    """None or blank means "use the default". Otherwise a whole number of minutes in range."""
    if value is None or value == "":
        return None
    try:
        minutes = int(value)
    except (TypeError, ValueError):
        raise ValueError("Session timeout must be a whole number of minutes")
    if not MIN_IDLE_MINUTES <= minutes <= MAX_IDLE_MINUTES:
        raise ValueError(f"Session timeout must be between {MIN_IDLE_MINUTES} and {MAX_IDLE_MINUTES} minutes")
    return minutes


def idle_minutes_for(user):
    """The lowest timeout that applies to this user, across all their roles and dashboards."""
    from utils.rolePermissionManagement import user_timeout_candidates

    user_type = _USER_TYPES.get(type(user).__name__)
    if not user_type:
        return DEFAULT_IDLE_MINUTES
    candidates = user_timeout_candidates(user_type, user.id)
    return min(candidates) if candidates else DEFAULT_IDLE_MINUTES


def idle_deadline(user):
    """When this user's session ends if they stay inactive from now on."""
    return datetime.utcnow() + timedelta(minutes=idle_minutes_for(user))


class MeSessionAPI(MethodView):
    """The signed-in user's idle policy. Calling it also renews the session (login_required does that)."""

    def get(self):
        user = request.user
        expires = getattr(user, "token_expires_at", None)
        return jsonify({
            "idle_minutes": idle_minutes_for(user),
            "warning_seconds": WARNING_SECONDS,
            "expires_at": expires.isoformat() + "Z" if expires else None,
        }), 200


def register_session_routes(app):
    from utils.auth_middleware import login_required

    app.add_url_rule(
        "/api/me/session",
        view_func=login_required(MeSessionAPI.as_view("me_session")),
        methods=["GET"],
    )
