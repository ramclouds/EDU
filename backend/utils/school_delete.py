"""
Permanent school deletion (developer dashboard, danger zone).

Order of work, chosen so a failure can always be finished by running the delete again:

  1. Drop the school's Oracle user. Every school table and the school's own copy of its
     record go with it. Repeating this step is safe: a user that no longer exists is skipped.
  2. Remove the school's platform records in one transaction: domains, branding, mail
     settings, database connection records, and the school row itself. Developer audit
     entries are kept, with the school link cleared, so the history survives.

The request must include the school code typed exactly, and the requesting developer's own
password. Nothing is deleted on a wrong code or password.
"""

import logging

from flask import jsonify, request
from flask.views import MethodView
from sqlalchemy import delete, update
from sqlalchemy.exc import SQLAlchemyError

from utils.auth import bcrypt, db
from utils.database import PLATFORM_TABLE_NAMES
from utils.platform import School, audit, developer_required
from utils.school_export import verify_export
from utils.tenant_routing import drop_school_database

logger = logging.getLogger(__name__)

# Audit history is kept; only the link to the deleted school is removed.
KEEP_ROWS_UNLINKED = {"developer_audit_logs"}


def purge_platform_rows(school_pk):
    """Remove (or unlink) every platform row that belongs to the school. Returns counts by table.

    Runs inside the caller's transaction. Children are handled before their parents.
    """
    counts = {}
    for table in reversed(db.metadata.sorted_tables):
        if table.name not in PLATFORM_TABLE_NAMES or table.name == School.__tablename__:
            continue
        if "school_id" not in table.c:
            continue
        if table.name in KEEP_ROWS_UNLINKED:
            statement = update(table).where(table.c.school_id == school_pk).values(school_id=None)
        else:
            statement = delete(table).where(table.c.school_id == school_pk)
        counts[table.name] = max(db.session.execute(statement).rowcount or 0, 0)
    db.session.execute(delete(School.__table__).where(School.__table__.c.id == school_pk))
    return counts


class SchoolDeleteAPI(MethodView):
    @developer_required
    def post(self, school_id):
        school = db.session.get(School, school_id)
        if school is None:
            return jsonify({"error": "School not found.", "error_code": "NOT_FOUND"}), 404

        data = request.get_json(silent=True) or {}
        # Copy what we need now: the school row is gone after step 2.
        school_pk, name, code, database_name = school.id, school.name, school.school_code, school.database_name

        if (data.get("confirm_code") or "").strip() != code:
            return jsonify({
                "error": f"Type the school code {code} exactly to confirm.",
                "error_code": "CONFIRM_MISMATCH",
            }), 400
        if not bcrypt.check_password_hash(request.developer.password, data.get("password") or ""):
            return jsonify({
                "error": "Your password is incorrect. Nothing was deleted.",
                "error_code": "PASSWORD_MISMATCH",
            }), 403

        if not verify_export(school_pk, (data.get("export_id") or "").strip()):
            return jsonify({
                "error": "Download the school's backup before deleting it. The backup must have been made in the last hour.",
                "error_code": "EXPORT_REQUIRED",
            }), 409

        logger.warning("Deleting school %s (%s) requested by %s",
                       name, code, request.developer_username)

        # 1. The school's own database (idempotent).
        if database_name:
            drop_school_database(database_name)

        # 2. Platform records, in one transaction.
        try:
            counts = purge_platform_rows(school_pk)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Platform cleanup failed after school %s database was removed", code)
            return jsonify({
                "error": "The school's database was removed, but its platform records could not be cleared. "
                         "Run the delete again to finish.",
                "error_code": "PARTIAL_DELETE",
            }), 500

        removed = sum(counts.values())
        audit("school.deleted", detail=f"{name} ({code}); {removed} platform record(s) removed")
        return jsonify({
            "ok": True,
            "message": f"{name} was permanently deleted.",
            "platform_records_removed": removed,
        }), 200


def register_school_delete_routes(app):
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/delete",
        view_func=SchoolDeleteAPI.as_view("school_delete"),
        methods=["POST"],
    )
