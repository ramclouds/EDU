"""
Central error handling for EDU System.

  * AppError and subclasses: raise these anywhere to return a clean JSON error with a status code.
  * translate_db_error(): maps Oracle / SQLAlchemy errors to safe messages. It never returns SQL,
    parameters, or credentials.
  * retry_transient(): retries short connection failures (for example, an Autonomous DB waking up).
  * register_error_handlers(app): every failure becomes JSON with a request id; the full
    traceback goes to the log, not to the client.
  * configure_logging(): console plus rotating file log, with passwords and tokens redacted.

Response shape (unchanged for the frontend, which reads "error"):
    {"error": "<message>", "code": "<machine_code>", "request_id": "<id>"}
In development, a "detail" field may include the underlying error text. It is never sent in production.
"""

import logging
import os
import re
import time
import uuid
from functools import wraps
from logging.handlers import RotatingFileHandler
from pathlib import Path

logger = logging.getLogger("edu")


# ----------------------------------------------------------------- application errors
class AppError(Exception):
    """Raise from any module. The message is shown to the user, so keep it free of internal detail."""

    status = 500
    code = "internal_error"
    message = "Something went wrong. Please try again."

    def __init__(self, message=None, *, status=None, code=None):
        self.message = message or self.message
        super().__init__(self.message)
        if status is not None:
            self.status = status
        if code is not None:
            self.code = code


class ValidationFailed(AppError):
    status, code, message = 400, "validation_error", "The request is invalid."


class Unauthorized(AppError):
    status, code, message = 401, "unauthorized", "Please sign in again."


class Forbidden(AppError):
    status, code, message = 403, "forbidden", "You do not have permission for this action."


class NotFoundError(AppError):
    status, code, message = 404, "not_found", "The requested item was not found."


class Conflict(AppError):
    status, code, message = 409, "conflict", "This conflicts with existing data."


class ServiceUnavailable(AppError):
    status, code = 503, "service_unavailable"
    message = "The service is temporarily unavailable. Please try again shortly."


# ----------------------------------------------------------------- Oracle error translation
# (prefix, number) -> (status, code, safe message, category)
_ORACLE_MAP = {
    ("ORA", "1"): (409, "duplicate_value", "A record with the same value already exists.", "constraint"),
    ("ORA", "2291"): (400, "parent_missing", "A related record does not exist.", "constraint"),
    ("ORA", "2292"): (409, "record_in_use", "This item is in use and cannot be removed.", "constraint"),
    ("ORA", "1400"): (400, "required_field", "A required field is missing.", "constraint"),
    ("ORA", "12899"): (400, "value_too_long", "A value is too long for its field.", "constraint"),
    ("ORA", "1722"): (400, "invalid_number", "A number field has an invalid value.", "data"),
    ("ORA", "1861"): (400, "invalid_date", "A date field has an invalid value.", "data"),
    ("ORA", "1843"): (400, "invalid_date", "A date field has an invalid value.", "data"),
    # Connectivity: the database is unreachable or the connection dropped. Worth retrying.
    ("ORA", "12506"): (503, "service_unavailable", None, "transient"),
    ("ORA", "12541"): (503, "service_unavailable", None, "transient"),
    ("ORA", "12170"): (503, "service_unavailable", None, "transient"),
    ("ORA", "12514"): (503, "service_unavailable", None, "transient"),
    ("ORA", "12537"): (503, "service_unavailable", None, "transient"),
    ("ORA", "12545"): (503, "service_unavailable", None, "transient"),
    ("ORA", "3113"): (503, "service_unavailable", None, "transient"),
    ("ORA", "3114"): (503, "service_unavailable", None, "transient"),
    ("ORA", "3135"): (503, "service_unavailable", None, "transient"),
    ("ORA", "3127"): (503, "service_unavailable", None, "transient"),
    ("DPY", "6005"): (503, "service_unavailable", None, "transient"),
    ("DPY", "6000"): (503, "service_unavailable", None, "transient"),
    # Configuration or authentication: retrying will not help. Logged as critical.
    ("ORA", "1017"): (503, "database_config_error", None, "config"),
    ("ORA", "28000"): (503, "database_config_error", None, "config"),
    ("ORA", "28001"): (503, "database_config_error", None, "config"),
    ("ORA", "12154"): (503, "database_config_error", None, "config"),
    ("ORA", "12505"): (503, "database_config_error", None, "config"),
}
_CODE_RE = re.compile(r"\b(ORA|DPY)-(\d{4,5})\b")
_CONFIG_MESSAGE = "The database connection is not configured correctly. The administrator has been notified."


def translate_db_error(exc):
    """Return (status, code, message, category) for any database exception. Never raises."""
    text = str(exc)
    orig = getattr(exc, "orig", None)
    if orig is not None:
        text = f"{text} {orig}"
    match = _CODE_RE.search(text)
    if match:
        key = (match.group(1), str(int(match.group(2))))
        if key in _ORACLE_MAP:
            status, code, message, category = _ORACLE_MAP[key]
            if message is None:
                message = _CONFIG_MESSAGE if category == "config" else AppError.message
                if category == "transient":
                    message = ServiceUnavailable.message
            return status, code, message, category
    return 500, "database_error", "A database error occurred. Please try again.", "unknown"


def retry_transient(attempts=3, delay_seconds=1.5):
    """Retry a call when it fails with a transient database error. The last error is re-raised."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last = None
            for attempt in range(1, attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:  # noqa: BLE001 - classified below, re-raised if not transient
                    last = exc
                    if translate_db_error(exc)[3] != "transient" or attempt == attempts:
                        raise
                    logger.warning("Transient database error (attempt %s/%s), retrying: %s",
                                   attempt, attempts, type(exc).__name__)
                    time.sleep(delay_seconds * attempt)
            raise last  # pragma: no cover - loop always returns or raises

        return wrapper

    return decorator


# ----------------------------------------------------------------- logging
_REDACT_RE = re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)(\s*[=:]\s*|\s+is\s+)\S+")


class RedactFilter(logging.Filter):
    """Masks passwords and tokens that end up in log messages."""

    def filter(self, record):
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - a bad format string must not hide the record
            return True
        redacted = _REDACT_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}***", message)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


def configure_logging():
    """Console plus rotating file log. Safe to call more than once."""
    root = logging.getLogger()
    if getattr(root, "_edu_configured", False):
        return
    level = (os.getenv("LOG_LEVEL") or "INFO").upper()
    root.setLevel(getattr(logging, level, logging.INFO))
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    redact = RedactFilter()

    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(redact)
    root.addHandler(console)

    log_dir = Path(os.getenv("LOG_DIR") or Path(__file__).resolve().parent.parent / "logs")
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_dir / "app.log", maxBytes=10 * 1024 * 1024,
                                      backupCount=5, encoding="utf-8")
        handler.setFormatter(fmt)
        handler.addFilter(redact)
        root.addHandler(handler)
    except OSError as exc:
        root.warning("File logging disabled (%s); logging to console only", exc)

    logging.getLogger("oracledb").setLevel(logging.WARNING)
    root._edu_configured = True


# ----------------------------------------------------------------- Flask integration
def _is_development():
    return (os.getenv("FLASK_ENV") or "development").lower() == "development"


def register_error_handlers(app):
    """Attach JSON handlers for every failure. Call once from create_app()."""
    from flask import g, jsonify, request
    from werkzeug.exceptions import HTTPException

    @app.before_request
    def _assign_request_id():
        incoming = (request.headers.get("X-Request-ID") or "").strip()
        g.request_id = incoming[:64] if incoming else uuid.uuid4().hex

    def _respond(status, code, message, detail=None):
        body = {"error": message, "code": code, "request_id": g.get("request_id")}
        if detail and _is_development():
            body["detail"] = detail[:300]
        response = jsonify(body)
        response.status_code = status
        response.headers["X-Request-ID"] = body["request_id"] or ""
        return response

    def _where():
        return f"{request.method} {request.path}"

    @app.errorhandler(AppError)
    def _handle_app_error(exc):
        if exc.status >= 500:
            logger.error("%s on %s", exc.code, _where(), exc_info=exc)
        else:
            logger.info("%s %s on %s", exc.status, exc.code, _where())
        return _respond(exc.status, exc.code, exc.message)

    @app.errorhandler(HTTPException)
    def _handle_http(exc):
        messages = {404: "API not found", 405: "Method not allowed"}
        code = (exc.name or "error").lower().replace(" ", "_")
        message = messages.get(exc.code) or exc.description or exc.name
        if exc.code and exc.code >= 500:
            logger.error("HTTP %s on %s", exc.code, _where(), exc_info=exc)
        return _respond(exc.code or 500, code, message)

    @app.errorhandler(Exception)
    def _handle_unexpected(exc):
        from utils.auth import db
        from sqlalchemy.exc import SQLAlchemyError

        if isinstance(exc, SQLAlchemyError):
            try:
                db.session.rollback()  # a failed statement leaves the session unusable otherwise
            except Exception:  # noqa: BLE001 - the original error is what matters
                logger.exception("Session rollback failed")
            status, code, message, category = translate_db_error(exc)
            logger.error("Database error (%s) on %s", category, _where(), exc_info=exc)
            return _respond(status, code, message, detail=f"{type(exc).__name__}: {exc}")

        logger.exception("Unhandled error on %s", _where())
        return _respond(500, "internal_error", "Internal server error",
                        detail=f"{type(exc).__name__}: {exc}")

    return app
