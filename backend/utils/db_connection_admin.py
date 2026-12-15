# Developer API for per-school database connections. See utils/db_connections.py for the
# lifecycle and the privacy rules.

import logging
import threading
from datetime import datetime
from types import SimpleNamespace

import sqlalchemy as sa
from flask import current_app, jsonify, request
from flask.views import MethodView
from sqlalchemy.exc import SQLAlchemyError

from utils import secret_box
from utils.auth import db
from utils.db_connections import (
    KEY_ENV,
    MIGRATION_DONE,
    MIGRATION_FAILED,
    MIGRATION_IDLE,
    MIGRATION_RUNNING,
    MODE_EXTERNAL,
    MODE_PLATFORM,
    STATUS_INITIALIZED,
    STATUS_NOT_CONFIGURED,
    STATUS_TEST_FAILED,
    STATUS_TESTED,
    STATUS_UNTESTED,
    ConnectionSettingsError,
    SchoolDbConnection,
    check_addresses,
    check_target_is_empty,
    copy_school_data,
    initialize_tables,
    loopback_allowed,
    resolve_network_mode,
    migration_is_stale,
    open_engine,
    resolve_addresses,
    run_test,
    sanitize_error,
    serialize_settings,
    validate_settings,
    _tenant_tables,
)
from utils.platform import School, DeveloperAuditLog, audit, developer_required
from utils.tenant_routing import invalidate_tenant_cache, platform_scope

logger = logging.getLogger(__name__)

CONNECTION_FIELDS = ("network", "host", "port", "database_name", "username", "ssl_mode", "compressed")


def _norm(value):
    """Compare settings as text. A checkbox's False and a missing value must not look like a change."""
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value or "")


# ------------------------------------------------------------------ helpers
def _now():
    return datetime.utcnow()


def _get_school(school_id):
    return db.session.get(School, school_id)


def _get_or_create_row(school_id):
    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
    if row is None:
        row = SchoolDbConnection(school_id=school_id)
        db.session.add(row)
        db.session.flush()
    return row


def _settings_view(row):
    """The row as an object run_test() and open_engine() can read."""
    return SimpleNamespace(
        network=row.network, host=row.host, port=row.port or 3306,
        database_name=row.database_name, username=row.username, ssl_mode=row.ssl_mode,
        compressed=bool(row.compressed),
    )


def _decrypt_for(row):
    password = secret_box.decrypt(row.password_enc, key_env=KEY_ENV) if row.password_enc else None
    ca = secret_box.decrypt(row.ca_pem_enc, key_env=KEY_ENV) if row.ca_pem_enc else None
    return password, ca


def _actions(school, row):
    active = row.mode == MODE_EXTERNAL
    running = row.migration_state == MIGRATION_RUNNING
    has_settings = bool(row.host and row.database_name)
    stale = migration_is_stale(row.migration_state, row.migration_heartbeat_at, _now())
    return {
        "can_save": not active and not running,
        "can_test": has_settings and not running,
        "can_initialize": not active and not running and row.status in (STATUS_TESTED, STATUS_INITIALIZED),
        "can_move": not active and not running and row.status == STATUS_INITIALIZED,
        "can_use_existing": not active and not running and row.status in (STATUS_TESTED, STATUS_INITIALIZED),
        "can_revert": active and not running,
        "can_reset_migration": running and stale or row.migration_state == MIGRATION_FAILED,
    }


def _migration_payload(row):
    import json
    progress = {}
    if row.migration_progress:
        try:
            progress = json.loads(row.migration_progress)
        except ValueError:
            progress = {}
    stale = migration_is_stale(row.migration_state, row.migration_heartbeat_at, _now())
    return {
        "state": row.migration_state or MIGRATION_IDLE,
        "progress": progress,
        "error": row.migration_error,
        "started_at": row.migration_started_at.isoformat() if row.migration_started_at else None,
        "heartbeat_at": row.migration_heartbeat_at.isoformat() if row.migration_heartbeat_at else None,
        "finished_at": row.migration_finished_at.isoformat() if row.migration_finished_at else None,
        "started_by": row.migration_started_by,
        "stale": stale,
    }


def _payload(school, row):
    return {
        "school": {"id": school.id, "name": school.name, "tenant_id": school.tenant_id},
        "mode": row.mode or MODE_PLATFORM,
        "active": row.mode == MODE_EXTERNAL,
        "settings": serialize_settings(row),
        "status": row.status or STATUS_NOT_CONFIGURED,
        "status_message": row.status_message,
        "tested_at": row.tested_at.isoformat() if row.tested_at else None,
        "latency_ms": row.latency_ms,
        "server_version": row.server_version,
        "consent": {
            "name": row.consent_name,
            "reference": row.consent_reference,
            "confirmed_at": row.consent_confirmed_at.isoformat() if row.consent_confirmed_at else None,
            "recorded_by": row.consent_recorded_by,
        } if row.consent_confirmed_at else None,
        "activated_at": row.activated_at.isoformat() if row.activated_at else None,
        "platform_database": school.database_name,
        "migration": _migration_payload(row),
        "actions": _actions(school, row),
    }


def _audit_direct(action, school, actor, detail):
    """Audit entry from a background job (no request context)."""
    try:
        db.session.add(DeveloperAuditLog(
            developer_username=actor,
            action=action,
            school_id=school.id if school else None,
            school_name=school.name if school else None,
            detail=detail,
        ))
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        logger.exception("Failed to write audit entry %s", action)


def _actor():
    return getattr(request, "developer_username", None) or "developer"


# ------------------------------------------------------------------ background move
def _set_progress(school_id, table, copied, total, progress_state):
    import json
    with platform_scope():
        row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
        if row is None:
            return
        progress_state[table] = {"copied": copied, "total": total}
        row.migration_progress = json.dumps(progress_state)
        row.migration_heartbeat_at = _now()
        db.session.commit()


def _heartbeat(school_id):
    with platform_scope():
        row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
        if row is not None:
            row.migration_heartbeat_at = _now()
            db.session.commit()


# The two helpers below expect the caller to be inside platform_scope() already.
# platform_scope() resets the session when it opens and closes, so opening it again
# here would detach the objects the caller is still using.
def _fail_move_locked(school_id, actor, message):
    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
    school = db.session.get(School, school_id)
    if row is not None:
        row.migration_state = MIGRATION_FAILED
        row.migration_error = message[:2000]
        row.migration_finished_at = _now()
        db.session.commit()
    _audit_direct("db.move_failed", school, actor, message[:500])
    invalidate_tenant_cache()


def _activate_locked(school_id, actor, detail):
    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
    school = db.session.get(School, school_id)
    row.mode = MODE_EXTERNAL
    row.activated_at = _now()
    row.migration_state = MIGRATION_DONE if detail.startswith("move") else MIGRATION_IDLE
    row.migration_finished_at = _now()
    row.migration_error = None
    db.session.commit()
    _audit_direct("db.activated", school, actor, detail)
    invalidate_tenant_cache()


def _run_move(app, school_id, actor):
    with app.app_context():
        target = None
        try:
            with platform_scope():
                school = db.session.get(School, school_id)
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                source_name = school.database_name
                if not source_name:
                    raise RuntimeError("The school has no platform database to copy from")
                conn = _settings_view(row)
                password, ca = _decrypt_for(row)

            target = open_engine(
                {"host": conn.host, "port": conn.port, "username": conn.username,
                 "database_name": conn.database_name, "ssl_mode": conn.ssl_mode, "compressed": bool(conn.compressed)},
                password, ca,
            )
            from utils.tenant_routing import tenant_engine
            source = tenant_engine(source_name)  # school is still on the platform database

            initialize_tables(target, None)
            blockers = check_target_is_empty(target, school_id)
            if blockers:
                raise RuntimeError(
                    "The new database already contains data in: "
                    + ", ".join(blockers[:8])
                    + ". Empty it, or use the existing-database option if it already holds this school's data."
                )

            state = {}
            copy_school_data(
                source, target, school_id,
                progress=lambda table, copied, total: _set_progress(school_id, table, copied, total, state),
                heartbeat=lambda: _heartbeat(school_id),
            )
            with platform_scope():
                _activate_locked(school_id, actor, "move: all rows copied and verified, school switched")
        except Exception as exc:  # the job must always end in a known state
            logger.exception("Database move failed for school %s", school_id)
            secrets = []
            try:
                with platform_scope():
                    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                    if row is not None and row.password_enc:
                        secrets.append(secret_box.decrypt(row.password_enc, key_env=KEY_ENV))
            except Exception:
                pass
            message = sanitize_error(exc, secrets=secrets) or "Move failed"
            with platform_scope():
                _fail_move_locked(
                    school_id, actor,
                    f"{message}. The school is still on its previous database. If the new database "
                    "has partial data, empty it before trying again.",
                )
        finally:
            if target is not None:
                target.dispose()


def start_move(school_id, actor):
    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
    row.migration_state = MIGRATION_RUNNING
    row.migration_progress = "{}"
    row.migration_error = None
    row.migration_started_at = _now()
    row.migration_heartbeat_at = _now()
    row.migration_finished_at = None
    row.migration_started_by = actor
    db.session.commit()
    invalidate_tenant_cache()  # this worker blocks tenant requests now; others within the cache TTL
    app = current_app._get_current_object()
    thread = threading.Thread(
        target=_run_move, args=(app, school_id, actor), name=f"db-move-{school_id}", daemon=True
    )
    thread.start()


def _required_tables_present(engine, school_id):
    from sqlalchemy import inspect, text
    names = set(inspect(engine).get_table_names())
    missing = [t.name for t in _tenant_tables() if t.name not in names]
    if missing:
        return f"missing tables: {', '.join(missing[:8])}"
    with engine.connect() as c:
        found = c.execute(text("SELECT COUNT(*) FROM schools WHERE id = :sid"), {"sid": school_id}).scalar()
    if not found:
        return "the database does not contain this school's record"
    return None


# ------------------------------------------------------------------ views
class DbConnectionAPI(MethodView):
    decorators = [developer_required]

    def get(self, school_id):
        with platform_scope():
            school = _get_school(school_id)
            if not school:
                return jsonify({"error": "School not found"}), 404
            row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
            if row is None:
                row = SchoolDbConnection(school_id=school_id, mode=MODE_PLATFORM,
                                         status=STATUS_NOT_CONFIGURED, migration_state=MIGRATION_IDLE)
            return jsonify(_payload(school, row)), 200

    def put(self, school_id):
        data = request.get_json(silent=True) or {}
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = _get_or_create_row(school_id)

                if row.migration_state == MIGRATION_RUNNING:
                    return jsonify({"error": "A move is running. Wait for it to finish."}), 409

                active = row.mode == MODE_EXTERNAL
                changed = []
                for key in CONNECTION_FIELDS:
                    current = getattr(row, key)
                    if key == "compressed":
                        current = bool(current)
                    if key in data and _norm(data.get(key)) != _norm(current):
                        changed.append(key)
                if data.get("ca_pem"):
                    changed.append("ca_pem")

                if active and changed:
                    return jsonify({
                        "error": (
                            "This school is on its own database. Revert to the platform database "
                            "before changing connection details. You can still rotate the password."
                        ),
                        "error_code": "ACTIVE_CONNECTION_LOCKED",
                    }), 409

                base = {}
                if row.host:
                    base = {
                        "network": row.network, "host": row.host, "port": row.port,
                        "database_name": row.database_name, "username": row.username,
                        "ssl_mode": row.ssl_mode, "compressed": bool(row.compressed), "keep_ca": True,
                        "comment": row.comment,
                    }
                merged = {**base, **{k: data[k] for k in CONNECTION_FIELDS + ("ca_pem", "comment") if k in data}}
                merged.update({
                    "password": data.get("password"),
                    "consent_name": data.get("consent_name"),
                    "consent_reference": data.get("consent_reference"),
                    "consent_confirmed": data.get("consent_confirmed"),
                })
                if "ca_pem" in data and not data.get("ca_pem"):
                    merged.pop("ca_pem", None)

                try:
                    cleaned = validate_settings(merged, existing_has_password=bool(row.password_enc))
                except ConnectionSettingsError as exc:
                    return jsonify({"error": str(exc)}), 400

                if active and cleaned["password"]:
                    # Password rotation on a live connection: prove the new password first.
                    candidate = SimpleNamespace(
                        network=row.network, host=row.host, port=row.port or 3306,
                        database_name=row.database_name, username=row.username, ssl_mode=row.ssl_mode,
        compressed=bool(row.compressed),
                    )
                    _, stored_ca = _decrypt_for(row)
                    report = run_test(candidate, cleaned["password"], stored_ca)
                    if not report["ok"]:
                        return jsonify({
                            "error": "The new password did not connect. The stored password was kept.",
                            "report": report,
                        }), 400

                if not active:
                    try:
                        cleaned["network"] = resolve_network_mode(
                            cleaned["host"], cleaned["port"], cleaned["network"], cleaned["ssl_mode"],
                        )
                    except ConnectionSettingsError as exc:
                        return jsonify({"error": str(exc)}), 400
                    row.network = cleaned["network"]
                    row.host = cleaned["host"]
                    row.port = cleaned["port"]
                    row.database_name = cleaned["database_name"]
                    row.username = cleaned["username"]
                    row.ssl_mode = cleaned["ssl_mode"]
                    row.compressed = cleaned["compressed"]
                    if cleaned["ca_pem"]:
                        row.ca_pem_enc = secret_box.encrypt(cleaned["ca_pem"], key_env=KEY_ENV)
                    elif cleaned["ssl_mode"] == "DISABLED":
                        row.ca_pem_enc = None
                if cleaned["password"]:
                    row.password_enc = secret_box.encrypt(cleaned["password"], key_env=KEY_ENV)
                if active and cleaned["ca_pem"]:
                    row.ca_pem_enc = secret_box.encrypt(cleaned["ca_pem"], key_env=KEY_ENV)

                # The comment is a note for the developer, so it can change at any time.
                row.comment = cleaned["comment"]
                if cleaned["consent_given"]:
                    row.consent_name = cleaned["consent_name"]
                    row.consent_reference = cleaned["consent_reference"]
                    row.consent_confirmed_at = _now()
                    row.consent_recorded_by = _actor()[:60]
                row.settings_changed_at = _now()

                if changed or cleaned["password"]:
                    if not active:
                        row.status = STATUS_UNTESTED
                        row.status_message = "Settings changed. Test the connection again."
                        row.tested_at = None
                        row.latency_ms = None
                        row.server_version = None
                db.session.commit()

                detail = "password rotated" if (active and cleaned["password"]) else (
                    f"{cleaned['network']} {cleaned['host']}:{cleaned['port']} / {cleaned['database_name']}"
                    + (" (password set)" if cleaned["password"] else "")
                )
                audit("db.settings_saved", school=school, detail=detail)
                return jsonify({"message": "Connection settings saved", **_payload(school, row)}), 200
        except secret_box.SecretKeyMissing as exc:
            db.session.rollback()
            return jsonify({"error": str(exc), "error_code": "ENCRYPTION_KEY_MISSING"}), 503
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Saving database connection failed")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionTestAPI(MethodView):
    decorators = [developer_required]

    def post(self, school_id):
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                if row is None or not (row.host and row.database_name):
                    return jsonify({"error": "Save the connection settings first"}), 400
                if row.migration_state == MIGRATION_RUNNING:
                    return jsonify({"error": "A move is running. Wait for it to finish."}), 409

                password, ca = _decrypt_for(row)
                report = run_test(_settings_view(row), password, ca)

                row.tested_at = _now()
                row.latency_ms = report.get("latency_ms")
                row.server_version = report.get("server_version")
                if report["ok"]:
                    row.status_message = "Connection verified"
                    if row.mode != MODE_EXTERNAL and row.status != STATUS_INITIALIZED:
                        row.status = STATUS_TESTED
                else:
                    failed = next((s for s in report["steps"] if not s["ok"]), None)
                    row.status_message = (failed["detail"] if failed else "Connection failed")[:500]
                    if row.mode != MODE_EXTERNAL:
                        row.status = STATUS_TEST_FAILED
                db.session.commit()
                audit("db.tested", school=school, detail=("ok" if report["ok"] else "failed: " + (row.status_message or ""))[:300])
                return jsonify({"report": report, **_payload(school, row)}), 200
        except secret_box.SecretKeyMissing as exc:
            db.session.rollback()
            return jsonify({"error": str(exc), "error_code": "ENCRYPTION_KEY_MISSING"}), 503
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Database test failed to save")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionInitializeAPI(MethodView):
    decorators = [developer_required]

    def post(self, school_id):
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                if row is None or row.mode == MODE_EXTERNAL:
                    return jsonify({"error": "Nothing to initialize for this school"}), 409
                if row.status not in (STATUS_TESTED, STATUS_INITIALIZED):
                    return jsonify({"error": "Test the connection successfully before initializing"}), 409

                password, ca = _decrypt_for(row)
                try:
                    resolved = resolve_addresses(row.host, row.port or 3306)
                    check_addresses(row.network, resolved, allow_loopback=loopback_allowed())
                except ConnectionSettingsError as exc:
                    return jsonify({"error": str(exc)}), 400

                engine = open_engine(
                    {"host": row.host, "port": row.port or 3306, "username": row.username,
                     "database_name": row.database_name, "ssl_mode": row.ssl_mode, "compressed": bool(row.compressed)},
                    password, ca,
                )
                try:
                    created = initialize_tables(engine, None)
                except Exception as exc:
                    message = sanitize_error(exc, secrets=[password])
                    row.status = STATUS_TEST_FAILED
                    row.status_message = f"Initialize failed: {message}"[:500]
                    db.session.commit()
                    audit("db.initialize_failed", school=school, detail=message[:300])
                    return jsonify({"error": row.status_message}), 400
                finally:
                    engine.dispose()

                row.status = STATUS_INITIALIZED
                row.status_message = f"Tables ready ({len(created)} created)"
                db.session.commit()
                audit("db.initialized", school=school, detail=f"created {len(created)} table(s)")
                return jsonify({"created_tables": created, **_payload(school, row)}), 200
        except secret_box.SecretKeyMissing as exc:
            db.session.rollback()
            return jsonify({"error": str(exc), "error_code": "ENCRYPTION_KEY_MISSING"}), 503
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Database initialize failed")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionMigrateAPI(MethodView):
    """POST: {"mode": "move" | "use_existing", "confirm": "<school id>"}"""
    decorators = [developer_required]

    def post(self, school_id):
        data = request.get_json(silent=True) or {}
        mode = str(data.get("mode") or "").strip().lower()
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                if row is None:
                    return jsonify({"error": "Save and test the connection first"}), 400

                if str(data.get("confirm") or "").strip().lower() != (school.tenant_id or "").lower():
                    return jsonify({"error": "Type the school's ID exactly to confirm this change"}), 400
                if row.mode == MODE_EXTERNAL:
                    return jsonify({"error": "This school already uses its own database"}), 409
                if row.migration_state == MIGRATION_RUNNING:
                    return jsonify({"error": "A move is already running"}), 409

                if mode == "move":
                    if row.status != STATUS_INITIALIZED:
                        return jsonify({"error": "Initialize the new database before moving data"}), 409
                    start_move(school_id, _actor())
                    audit("db.move_started", school=school, detail="all rows will be copied and verified")
                    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                    return jsonify({"message": "Move started", **_payload(school, row)}), 202

                if mode == "use_existing":
                    if row.status not in (STATUS_TESTED, STATUS_INITIALIZED):
                        return jsonify({"error": "Test the connection successfully first"}), 409
                    password, ca = _decrypt_for(row)
                    engine = open_engine(
                        {"host": row.host, "port": row.port or 3306, "username": row.username,
                         "database_name": row.database_name, "ssl_mode": row.ssl_mode, "compressed": bool(row.compressed)},
                        password, ca,
                    )
                    try:
                        problem = _required_tables_present(engine, school_id)
                    finally:
                        engine.dispose()
                    if problem:
                        return jsonify({
                            "error": f"This database is not ready for the school: {problem}. "
                                     "Initialize it, or move the data instead."
                        }), 400
                    _activate_locked(school_id, _actor(), "use existing database: switched without copying")
                    row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                    return jsonify({"message": "School now uses its own database", **_payload(school, row)}), 200

                return jsonify({"error": "Choose a mode: move or use_existing"}), 400
        except secret_box.SecretKeyMissing as exc:
            db.session.rollback()
            return jsonify({"error": str(exc), "error_code": "ENCRYPTION_KEY_MISSING"}), 503
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Database migrate request failed")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionRevertAPI(MethodView):
    """POST: {"confirm": "<school id>", "acknowledge_no_copy_back": true}"""
    decorators = [developer_required]

    def post(self, school_id):
        data = request.get_json(silent=True) or {}
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                if row is None or row.mode != MODE_EXTERNAL:
                    return jsonify({"error": "This school does not use its own database"}), 409
                if row.migration_state == MIGRATION_RUNNING:
                    return jsonify({"error": "A move is running"}), 409
                if str(data.get("confirm") or "").strip().lower() != (school.tenant_id or "").lower():
                    return jsonify({"error": "Type the school's ID exactly to confirm this change"}), 400
                if data.get("acknowledge_no_copy_back") is not True:
                    return jsonify({
                        "error": "Confirm that data written to the school's database since it was "
                                 "activated is NOT copied back to the platform database."
                    }), 400

                row.mode = MODE_PLATFORM
                row.activated_at = None
                row.status = STATUS_UNTESTED
                row.status_message = "Switched back to the platform database. Test the connection before using it again."
                db.session.commit()
                invalidate_tenant_cache()
                audit("db.reverted", school=school, detail="switched back to the platform database; no copy-back")
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                return jsonify({"message": "School switched back to the platform database", **_payload(school, row)}), 200
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Database revert failed")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionMigrationAPI(MethodView):
    decorators = [developer_required]

    def get(self, school_id):
        with platform_scope():
            row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
            if row is None:
                return jsonify({"migration": {"state": MIGRATION_IDLE, "progress": {}}}), 200
            return jsonify({"migration": _migration_payload(row)}), 200


class DbConnectionMigrationResetAPI(MethodView):
    decorators = [developer_required]

    def post(self, school_id):
        try:
            with platform_scope():
                school = _get_school(school_id)
                if not school:
                    return jsonify({"error": "School not found"}), 404
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                if row is None:
                    return jsonify({"error": "Nothing to reset"}), 409
                stale = migration_is_stale(row.migration_state, row.migration_heartbeat_at, _now())
                if not (stale or row.migration_state == MIGRATION_FAILED):
                    return jsonify({"error": "The move is still running. It can only be reset after it stops reporting."}), 409
                row.migration_state = MIGRATION_FAILED
                row.migration_error = (
                    "Reset by the developer after the move stopped. The school is still on its previous "
                    "database. Empty the new database before trying again."
                )
                row.migration_finished_at = _now()
                db.session.commit()
                invalidate_tenant_cache()
                audit("db.migration_reset", school=school, detail="stuck move reset")
                row = SchoolDbConnection.query.filter_by(school_id=school_id).first()
                return jsonify({"message": "Move reset", **_payload(school, row)}), 200
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Migration reset failed")
            return jsonify({"error": "Internal server error"}), 500


class DbConnectionAuditAPI(MethodView):
    decorators = [developer_required]

    def get(self, school_id):
        with platform_scope():
            rows = (
                DeveloperAuditLog.query.filter(
                    DeveloperAuditLog.school_id == school_id,
                    DeveloperAuditLog.action.like("db.%"),
                )
                .order_by(DeveloperAuditLog.created_at.desc(), DeveloperAuditLog.id.desc())
                .limit(50)
                .all()
            )
            return jsonify({"entries": [r.to_dict() for r in rows]}), 200


def register_database_routes(app):
    base = "/api/developer/schools/<int:school_id>/db-connection"
    app.add_url_rule(base, view_func=DbConnectionAPI.as_view("developer_school_db_connection"), methods=["GET", "PUT"])
    app.add_url_rule(f"{base}/test", view_func=DbConnectionTestAPI.as_view("developer_school_db_connection_test"), methods=["POST"])
    app.add_url_rule(f"{base}/initialize", view_func=DbConnectionInitializeAPI.as_view("developer_school_db_connection_initialize"), methods=["POST"])
    app.add_url_rule(f"{base}/migrate", view_func=DbConnectionMigrateAPI.as_view("developer_school_db_connection_migrate"), methods=["POST"])
    app.add_url_rule(f"{base}/revert", view_func=DbConnectionRevertAPI.as_view("developer_school_db_connection_revert"), methods=["POST"])
    app.add_url_rule(f"{base}/migration", view_func=DbConnectionMigrationAPI.as_view("developer_school_db_connection_migration"), methods=["GET"])
    app.add_url_rule(f"{base}/migration/reset", view_func=DbConnectionMigrationResetAPI.as_view("developer_school_db_connection_migration_reset"), methods=["POST"])
    app.add_url_rule("/api/developer/database-preflight", view_func=DbConnectionPreflightAPI.as_view("developer_database_preflight"), methods=["POST"])
    app.add_url_rule(f"{base}/audit", view_func=DbConnectionAuditAPI.as_view("developer_school_db_connection_audit"), methods=["GET"])


# ------------------------------------------------------------------ creating a school on its own server
def _connection_view(cleaned):
    return SimpleNamespace(
        network=cleaned["network"], host=cleaned["host"], port=cleaned["port"],
        database_name=cleaned["database_name"], username=cleaned["username"], ssl_mode=cleaned["ssl_mode"], compressed=cleaned["compressed"],
    )


def check_external_database(payload):
    """Validate and test a school's own database BEFORE anything is saved.

    Returns (cleaned, None) when the database is reachable and empty, otherwise
    (None, (body_dict, status)).
    """
    try:
        cleaned = validate_settings(payload, existing_has_password=False)
    except ConnectionSettingsError as exc:
        return None, ({"error": str(exc)}, 400)
    report = run_test(_connection_view(cleaned), cleaned["password"], cleaned["ca_pem"])
    if not report["ok"]:
        failed = next((st for st in report["steps"] if not st["ok"]), None)
        return None, ({
            "error": "Could not connect to the school's database. Nothing was saved. "
                     + ((failed or {}).get("detail") or ""),
            "report": report,
        }, 400)
    cleaned["network"] = report["network"]
    engine = open_engine(
        {"host": cleaned["host"], "port": cleaned["port"], "username": cleaned["username"],
         "database_name": cleaned["database_name"], "ssl_mode": cleaned["ssl_mode"], "compressed": cleaned["compressed"]},
        cleaned["password"], cleaned["ca_pem"],
    )
    try:
        existing = sa.inspect(engine).get_table_names()
    finally:
        engine.dispose()
    if existing:
        return None, ({
            "error": "That database already contains tables. Use an empty database for a new school, "
                     "or create the school on the platform and connect the existing data later.",
            "report": report,
        }, 400)
    return cleaned, None


def provision_external_school(snapshot, admin_values, cleaned, actor):
    """Create tables and the first Super Admin on the school's own server.

    On failure the tables this call created are dropped again (the database was verified
    empty first) and the exception is re-raised for the caller to undo the school row.
    """
    from utils.platform import provision_school_database
    engine = open_engine(
        {"host": cleaned["host"], "port": cleaned["port"], "username": cleaned["username"],
         "database_name": cleaned["database_name"], "ssl_mode": cleaned["ssl_mode"], "compressed": cleaned["compressed"]},
        cleaned["password"], cleaned["ca_pem"],
    )
    try:
        provisioned = provision_school_database(snapshot, admin_values, engine=engine)
        with platform_scope():
            row = SchoolDbConnection(
                school_id=snapshot["id"],
                mode=MODE_EXTERNAL,
                network=cleaned["network"],
                host=cleaned["host"],
                port=cleaned["port"],
                database_name=cleaned["database_name"],
                username=cleaned["username"],
                password_enc=secret_box.encrypt(cleaned["password"], key_env=KEY_ENV) if cleaned["password"] else None,
                ca_pem_enc=secret_box.encrypt(cleaned["ca_pem"], key_env=KEY_ENV) if cleaned["ca_pem"] else None,
                ssl_mode=cleaned["ssl_mode"], compressed=cleaned["compressed"],
                status=STATUS_INITIALIZED,
                status_message="Created on the school's own database server",
                comment=cleaned["comment"],
                consent_name=cleaned["consent_name"],
                consent_reference=cleaned["consent_reference"],
                consent_confirmed_at=_now() if cleaned["consent_given"] else None,
                consent_recorded_by=(actor or "developer")[:60] if cleaned["consent_given"] else None,
                settings_changed_at=_now(),
                activated_at=_now(),
                migration_state=MIGRATION_IDLE,
            )
            db.session.add(row)
            db.session.commit()
            school = db.session.get(School, snapshot["id"])
            _audit_direct("db.created_on_own_server", school, actor,
                          f"{cleaned['network']} {cleaned['host']}:{cleaned['port']} / {cleaned['database_name']}")
        invalidate_tenant_cache()
        return provisioned
    except Exception:
        try:
            from utils.db_connections import drop_tenant_tables
            drop_tenant_tables(engine)
        except Exception:
            logger.exception("Could not remove partly created tables on the school's server")
        raise
    finally:
        engine.dispose()


class DbConnectionPreflightAPI(MethodView):
    """POST: test a school's own database before the school exists (create wizard)."""
    decorators = [developer_required]

    def post(self):
        data = request.get_json(silent=True) or {}
        try:
            cleaned, error = check_external_database(data)
        except secret_box.SecretKeyMissing as exc:
            return jsonify({"error": str(exc), "error_code": "ENCRYPTION_KEY_MISSING"}), 503
        if error:
            body, status = error
            body.setdefault("report", None)
            return jsonify(body), status
        return jsonify({"ok": True, "message": "The database is reachable and empty. It can be used for this school."}), 200
