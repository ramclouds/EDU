"""Records every change a signed-in user makes through the API, on any dashboard.

After each successful change (POST, PUT, PATCH, DELETE) by a signed-in user, one row is written
to the school's activity log: who (name, real role), what (created / updated / deleted and the
record type), where (dashboard), and the outcome. Refused attempts (403) are recorded too.
Reads are not recorded, to keep the log useful. Sign-in itself is not recorded here.
"""
import csv
import io
import logging
import re
from datetime import date, timedelta

from flask import jsonify, request
from flask.views import MethodView

from utils.auth_middleware import login_required
from utils.Notifications import log_activity

logger = logging.getLogger(__name__)

CHANGE_METHODS = {"POST": "created", "PUT": "updated", "PATCH": "updated", "DELETE": "deleted"}

# Routine calls that would flood the log: marking things read, saving display preferences,
# and keep-alive pings.
SKIP_PARTS = ("/read", "/preferences", "/heartbeat", "/ping", "/notifications/read")

DASHBOARD_NAMES = {
    "accounts": "Accounts",
    "academic": "Academic",
    "hostel": "Hostel",
    "library": "Library",
    "hr": "HR",
    "timetable": "Academic",
    "developer": "Developer",
}


def _role_of(user):
    name = type(user).__name__
    return {
        "Admin": "admin",
        "Teacher": "teacher",
        "Student": "student",
        "NonTeachingStaff": "staff",
    }.get(name, name.lower())


def _name_of(user):
    full = f"{getattr(user, 'first_name', '') or ''} {getattr(user, 'last_name', '') or ''}".strip()
    return full or getattr(user, "username", None) or getattr(user, "email", None) or f"user #{user.id}"


def _split_path(path):
    parts = [p for p in path.strip("/").split("/") if p]
    # drop the API prefix and version (for example "api" or "y26")
    while parts and (parts[0] == "api" or re.fullmatch(r"y\d+|v\d+", parts[0])):
        parts = parts[1:]
    return parts


def _dashboard_and_resource(path):
    parts = _split_path(path)
    if not parts:
        return "General", "record"
    first = parts[0]
    if first == "admin" and len(parts) > 1:
        dashboard = DASHBOARD_NAMES.get(parts[1], parts[1].replace("-", " ").title())
        rest = parts[2:]
    else:
        dashboard = DASHBOARD_NAMES.get(first, first.replace("-", " ").title())
        rest = parts[1:]
    words = [p for p in rest if not re.fullmatch(r"\d+|<.*>", p)]
    resource = (words[-1] if words else parts[-1]).replace("-", " ").replace("_", " ")
    return dashboard, resource


def record_activity(response):
    """Flask after_request hook. Never changes the response, and never raises."""
    try:
        verb = CHANGE_METHODS.get(request.method)
        if not verb:
            return response
        path = request.path
        if any(part in path for part in SKIP_PARTS):
            return response
        user = getattr(request, "user", None)
        if user is None:
            return response  # not signed in (for example sign-in itself)

        status = response.status_code
        if status == 403:
            outcome = "was refused (not allowed)"
        elif status < 400:
            outcome = None
        else:
            return response  # validation or server errors are not recorded as activity

        dashboard, resource = _dashboard_and_resource(path)
        role = _role_of(user)
        name = _name_of(user)
        if outcome:
            action = f"{role}_denied"
            description = f"{name} ({role}) tried to {verb[:-1] if verb.endswith('d') else verb} {resource} on the {dashboard} dashboard but {outcome}."
        else:
            action = f"{resource.replace(' ', '_')}_{verb}"
            description = f"{name} ({role}) {verb} {resource} on the {dashboard} dashboard."
        log_activity(user_id=user.id, role=role, action=action, description=description)
    except Exception:  # auditing must never break the request
        logger.exception("Could not record activity")
    return response


def register_activity_audit(app):
    app.after_request(record_activity)
    register_activity_feed(app)


class ActivityFeedAPI(MethodView):
    """The school's activity log for administrators, filterable by dashboard, role, text and date."""

    decorators = [login_required]

    def get(self):
        from datetime import datetime as _dt

        from utils.accounts import current_school_id
        from utils.auth import Admin
        from utils.Notifications import ActivityLog

        if not isinstance(request.user, Admin):
            return jsonify({"success": False, "error": "Only school administrators can view the activity log."}), 403

        query = ActivityLog.query.filter(ActivityLog.school_id == current_school_id())
        dashboard = (request.args.get("dashboard") or "").strip()
        if dashboard:
            query = query.filter(ActivityLog.description.like(f"% on the {dashboard} dashboard%"))
        role = (request.args.get("role") or "").strip()
        if role:
            query = query.filter(ActivityLog.role == role)
        text = (request.args.get("q") or "").strip()
        if text:
            query = query.filter(ActivityLog.description.like(f"%{text}%"))
        try:
            if request.args.get("date_from"):
                query = query.filter(ActivityLog.created_at >= _dt.fromisoformat(request.args["date_from"]))
            if request.args.get("date_to"):
                end = _dt.fromisoformat(request.args["date_to"])
                query = query.filter(ActivityLog.created_at < end.replace(hour=0, minute=0, second=0) + timedelta(days=1))
        except ValueError:
            return jsonify({"success": False, "error": "Dates must look like 2026-11-30."}), 400

        limit = min(max(int(request.args.get("limit", 100) or 100), 1), 500)
        offset = max(int(request.args.get("offset", 0) or 0), 0)
        logs = query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).offset(offset).limit(limit).all()

        rows = [_serialize_activity(log) for log in logs]
        if request.args.get("format") == "csv":
            from flask import Response

            buf = io.StringIO()
            buf.write("\ufeff")
            writer = csv.writer(buf)
            writer.writerow(["Date and time", "Person", "Role", "Dashboard", "Action", "Details"])
            for r in rows:
                writer.writerow([r["time"], r["person"], r["role"], r["dashboard"], r["action"], r["details"]])
            return Response(
                buf.getvalue(),
                mimetype="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="activity-log-{date.today().isoformat()}.csv"'},
            )
        return jsonify({"success": True, "rows": rows, "has_more": len(logs) == limit}), 200


_ON_DASHBOARD = re.compile(r" on the (.+?) dashboard")


def _serialize_activity(log):
    description = log.description or ""
    person = description.split(" (")[0] if " (" in description else (log.role or "—")
    match = _ON_DASHBOARD.search(description)
    if log.action == "sign_in":
        dashboard = "Sign-in"
    elif match:
        dashboard = match.group(1)
    else:
        dashboard = "—"
    return {
        "id": log.id,
        "time": log.created_at.isoformat() if log.created_at else None,
        "person": person,
        "role": log.role or "",
        "dashboard": dashboard,
        "action": (log.action or "").replace("_", " "),
        "details": description,
    }


def register_activity_feed(app):
    app.add_url_rule("/api/activity/feed", view_func=ActivityFeedAPI.as_view("activity_feed"), methods=["GET"])
