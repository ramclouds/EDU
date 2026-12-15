"""Keeps database columns in step with the code.

When the code expects a column that a database does not have yet, the app adds it in development
(FLASK_ENV=development, or SCHEMA_AUTO_UPGRADE=1). In production it does not change the database;
it logs exactly which migration to run. Every addition is safe to run twice.
"""
import logging
import os

from sqlalchemy import inspect, text

logger = logging.getLogger(__name__)

# Columns added to each school's database after its first setup. (table, column, definition)
TENANT_COLUMNS = [
    ("admins", "totp_secret", "TEXT NULL"),
    ("admins", "totp_enabled", "TINYINT(1) NOT NULL DEFAULT 0"),
    ("admins", "totp_last_counter", "BIGINT NULL"),
    ("admins", "session_started_at", "DATETIME NULL"),
    ("teachers", "totp_secret", "TEXT NULL"),
    ("teachers", "totp_enabled", "TINYINT(1) NOT NULL DEFAULT 0"),
    ("teachers", "totp_last_counter", "BIGINT NULL"),
    ("teachers", "session_started_at", "DATETIME NULL"),
    ("students", "totp_secret", "TEXT NULL"),
    ("students", "totp_enabled", "TINYINT(1) NOT NULL DEFAULT 0"),
    ("students", "totp_last_counter", "BIGINT NULL"),
    ("students", "session_started_at", "DATETIME NULL"),
    ("non_teaching_staff", "totp_secret", "TEXT NULL"),
    ("non_teaching_staff", "totp_enabled", "TINYINT(1) NOT NULL DEFAULT 0"),
    ("non_teaching_staff", "totp_last_counter", "BIGINT NULL"),
    ("non_teaching_staff", "session_started_at", "DATETIME NULL"),
    ("fee_payments", "paid_at", "DATETIME NULL"),
    ("rbac_roles", "session_timeout_minutes", "INT NULL"),
    ("rbac_role_permissions", "session_timeout_minutes", "INT NULL"),
]

# Columns on the platform database (the developers table)
PLATFORM_COLUMNS = [
    ("developers", "session_started_at", "DATETIME NULL"),
]


def _auto_upgrade():
    return os.getenv("FLASK_ENV", "development") == "development" or os.getenv("SCHEMA_AUTO_UPGRADE") == "1"


def _missing_columns(engine, wanted):
    insp = inspect(engine)
    existing_tables = set(insp.get_table_names())  # one query for all tables
    column_cache = {}
    missing = []
    for table, column, definition in wanted:
        if table not in existing_tables:
            continue  # the table itself is created by its own setup
        if table not in column_cache:
            column_cache[table] = {c["name"] for c in insp.get_columns(table)}
        if column not in column_cache[table]:
            missing.append((table, column, definition))
    return missing


def _apply(engine, missing, label):
    if not missing:
        return
    if not _auto_upgrade():
        logger.error(
            "%s is missing %d column(s): %s. Run the matching migration SQL file before using these features.",
            label, len(missing), ", ".join(f"{t}.{c}" for t, c, _ in missing),
        )
        return
    with engine.begin() as conn:
        for table, column, definition in missing:
            conn.execute(text(f"ALTER TABLE `{table}` ADD COLUMN `{column}` {definition}"))
            logger.warning("Added missing column %s.%s to %s (development upgrade)", table, column, label)


def _widen_developer_secret(engine):
    """The developer's two-step secret was widened to hold the encrypted value."""
    insp = inspect(engine)
    if not insp.has_table("developers"):
        return
    col = next((c for c in insp.get_columns("developers") if c["name"] == "totp_secret"), None)
    if col is None or getattr(col["type"], "length", None) is None or col["type"].length >= 255:
        return
    if not _auto_upgrade():
        logger.error("developers.totp_secret is too short for encrypted secrets. Run migrations_phase33_developer_sessions.sql.")
        return
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE `developers` MODIFY `totp_secret` VARCHAR(255) NULL"))
        logger.warning("Widened developers.totp_secret to VARCHAR(255) (development upgrade)")


def ensure_platform(engine):
    _apply(engine, _missing_columns(engine, PLATFORM_COLUMNS), "The platform database")
    _widen_developer_secret(engine)


def ensure_tenant(engine):
    """Run for a school's database. Creates missing tables, then adds missing columns.

    Tables are created first, parents before children, so a new or incomplete school
    database never tries to add rbac_school_session_timeouts before rbac_roles exists.
    """
    from utils.people_profile import StaffBankAccount
    from utils.rolePermissionManagement import RBACRole, RBACSchoolSessionTimeout
    from utils.tenant_routing import create_missing_tables

    create_missing_tables(engine, [
        RBACRole.__table__,
        RBACSchoolSessionTimeout.__table__,
        StaffBankAccount.__table__,
    ])
    _apply(engine, _missing_columns(engine, TENANT_COLUMNS), "A school database")
