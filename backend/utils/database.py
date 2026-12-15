"""
Database layer for EDU System: Oracle connections, column types, schema creation and
checks, school provisioning and encrypted credentials.

Everything that creates, checks or connects to a database lives here. Business queries
stay in their own modules and use the sessions this module provides.

Sections:
  1. Connection settings (ORACLE_* environment variables)
  2. Column types Oracle lacks (TIME, JSON)
  3. Platform table list and metadata preparation
  4. Schema guard: adds columns older schemas are missing
  5. School provisioning: one Oracle user per school, schema apply, encrypted credentials
"""

import json
import logging
import os
import re
import secrets
from datetime import time

from sqlalchemy import Identity, Integer, String, UniqueConstraint, inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.types import TypeDecorator, UnicodeText

from utils.errors import AppError, retry_transient, translate_db_error

logger = logging.getLogger(__name__)


# ----------------------------------------------------------------- 1. connection settings

DRIVER = "oracle+oracledb"


def required(name):
    value = (os.getenv(name) or "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set. See backend/.env.example.")
    return value


def wallet_args():
    args = {}
    wallet = (os.getenv("ORACLE_WALLET_DIR") or "").strip()
    if wallet:
        args["config_dir"] = wallet
        args["wallet_location"] = wallet
        pwd = (os.getenv("ORACLE_WALLET_PASSWORD") or "").strip()
        if pwd:
            args["wallet_password"] = pwd
    return args


def driver_kwargs(user, password):
    """Keyword arguments for oracledb.connect()."""
    return {"user": user, "password": password, "dsn": required("ORACLE_DSN"), **wallet_args()}


def sqlalchemy_url(user, password):
    """(URL, connect_args) for create_engine. The password is kept out of connect_args."""
    from sqlalchemy.engine import URL

    url = URL.create(DRIVER, username=user, password=password)
    return url, {"dsn": required("ORACLE_DSN"), **wallet_args()}


def platform_url():
    return sqlalchemy_url(required("ORACLE_PLATFORM_USER"), required("ORACLE_PLATFORM_PASSWORD"))


def admin_user():
    return required("ORACLE_USER"), required("ORACLE_PASSWORD")


# ----------------------------------------------------------------- 2. column types

class OracleTime(TypeDecorator):
    impl = String(8)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, str):
            return value
        return value.strftime("%H:%M:%S")

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        parts = [int(p) for p in value.split(":")]
        while len(parts) < 3:
            parts.append(0)
        return time(*parts[:3])


class OracleJSON(TypeDecorator):
    impl = UnicodeText
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(value, default=str)

    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(value)


# ----------------------------------------------------------------- 3. platform tables and metadata

PLATFORM_TABLE_NAMES = frozenset({
    "schools",
    "developers",
    "developer_audit_logs",
    "school_domains",
    "school_branding",
    "smtp_settings",
    "mail_broadcasts",
    "mail_deliveries",
    "developer_preferences",
    "school_db_connections",
    "school_oracle_accounts",
    "school_exports",
})


def platform_tables(metadata):
    return [t for t in metadata.sorted_tables if t.name in PLATFORM_TABLE_NAMES]


def drop_redundant_indexes(metadata):
    """Remove indexes whose column list is already covered by the primary key, a unique
    constraint, or a unique index. Returns the list of removed index names."""
    removed = []
    for table in metadata.tables.values():
        covered = set()
        if table.primary_key is not None and len(table.primary_key.columns):
            covered.add(tuple(c.name for c in table.primary_key.columns))
        for constraint in table.constraints:
            if isinstance(constraint, UniqueConstraint) and len(constraint.columns):
                covered.add(tuple(c.name for c in constraint.columns))
        # Unique indexes first, so the unique one survives and the plain duplicate goes.
        for index in sorted(list(table.indexes), key=lambda i: (not i.unique, i.name or "")):
            columns = tuple(c.name for c in index.columns)
            if not columns:
                continue
            if columns in covered:
                table.indexes.discard(index)
                removed.append(f"{table.name}.{index.name}")
            else:
                covered.add(columns)
    return removed


def ensure_identity_keys(metadata):
    """MySQL auto-numbers AUTO_INCREMENT keys on its own. Oracle needs an identity column,
    otherwise every INSERT that leaves id out fails with ORA-01400. Mark each single-column
    integer primary key as GENERATED BY DEFAULT AS IDENTITY. Returns the changed columns."""
    changed = []
    for table in metadata.tables.values():
        pk = list(table.primary_key.columns)
        if len(pk) != 1:
            continue
        column = pk[0]
        if column.identity is None and column.autoincrement is not False and isinstance(column.type, Integer):
            column.identity = Identity()
            changed.append(f"{table.name}.{column.name}")
    return changed


def prepare_metadata(metadata=None):
    """Load all models and clean the index definitions. Safe to call more than once."""
    from utils.auth import db
    import utils.school_oracle_account_model  # noqa: F401  registers SchoolOracleAccount

    metadata = metadata if metadata is not None else db.metadata
    identities = ensure_identity_keys(metadata)
    if identities:
        logger.info("Identity primary keys: %d table(s)", len(identities))
    removed = drop_redundant_indexes(metadata)
    if removed:
        logger.info("Skipped %d duplicate index(es) Oracle cannot create: %s",
                    len(removed), ", ".join(removed))
    return removed


def schema_snapshot(connection):
    """Every table and column in the connected schema, read in two queries (not one per table)."""
    tables = {row[0].lower() for row in connection.execute(text("SELECT table_name FROM user_tables"))}
    columns = {}
    rows = connection.execute(text("SELECT table_name, column_name FROM user_tab_columns"))
    for table_name, column_name in rows:
        columns.setdefault(table_name.lower(), set()).add(column_name.lower())
    return tables, columns


def create_missing_tables(engine, tables):
    """Create only the tables the schema does not have yet. Returns their names."""
    with engine.connect() as connection:
        existing_tables, _ = schema_snapshot(connection)
    missing = [t for t in tables if t.name.lower() not in existing_tables]
    if missing:
        db_metadata = missing[0].metadata
        db_metadata.create_all(bind=engine, tables=missing, checkfirst=False)
        logger.info("Created %d missing table(s): %s", len(missing), ", ".join(t.name for t in missing))
    return [t.name for t in missing]


def run_statements(engine, statements, batch_size=50):
    """Run DDL statements in as few round trips as possible: each batch is one PL/SQL block."""
    for start in range(0, len(statements), batch_size):
        batch = statements[start:start + batch_size]
        body = "\n".join(
            "  EXECUTE IMMEDIATE '" + stmt.replace("'", "''") + "';" for stmt in batch
        )
        with engine.begin() as connection:
            connection.execute(text(f"BEGIN\n{body}\nEND;"))


def sync_missing_columns(engine, tables):
    """Add any model column that an existing Oracle table lacks.

    The school schema SQL is generated from an older MySQL dump, so some model columns
    are missing. New columns are added as nullable, since existing rows cannot be given a
    NOT NULL value. Each table gets one ALTER that lists all its missing columns.
    Returns the list of "table.column" names that were added.
    """
    preparer = engine.dialect.identifier_preparer
    with engine.connect() as connection:
        existing_tables, existing_columns = schema_snapshot(connection)
    statements, added = [], []
    for table in tables:
        if table.name.lower() not in existing_tables:
            continue
        existing = existing_columns.get(table.name.lower(), set())
        missing = [c for c in table.columns if c.name.lower() not in existing]
        if not missing:
            continue
        definitions = ", ".join(
            f"{preparer.quote(c.name)} {c.type.compile(dialect=engine.dialect)}" for c in missing
        )
        statements.append(f"ALTER TABLE {preparer.quote(table.name)} ADD ({definitions})")
        names = [c.name for c in missing]
        added.extend(f"{table.name}.{name}" for name in names)
        logger.warning("Adding %d missing column(s) to %s: %s", len(names), table.name, ", ".join(names))
    if statements:
        run_statements(engine, statements)
    return added

# ----------------------------------------------------------------- 4. schema guard

# Columns added to each school's database after its first setup. (table, column, definition)
# Columns on the platform database (the developers table)
PLATFORM_COLUMNS = [
    ("developers", "session_started_at", "TIMESTAMP NULL"),
]


def _auto_upgrade():
    return os.getenv("FLASK_ENV", "development") == "development" or os.getenv("SCHEMA_AUTO_UPGRADE") == "1"


def _missing_columns(engine, wanted):
    insp = inspect(engine)
    missing = []
    for table, column, definition in wanted:
        if not insp.has_table(table):
            continue  # the table itself is created by its own setup
        names = {c["name"] for c in insp.get_columns(table)}
        if column not in names:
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
            conn.execute(text(f"ALTER TABLE {table} ADD ({column} {definition})"))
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
        conn.execute(text("ALTER TABLE developers MODIFY (totp_secret VARCHAR2(255 CHAR) NULL)"))
        logger.warning("Widened developers.totp_secret to VARCHAR(255) (development upgrade)")


def ensure_platform(engine):
    _apply(engine, _missing_columns(engine, PLATFORM_COLUMNS), "The platform database")
    _widen_developer_secret(engine)


def ensure_tenant(engine):
    """Run for a school's database. Adds missing columns and creates the new per-school timeout table."""
    # Every model column, not only the fixed list above. Adding a nullable column is idempotent
    # and safe, so this runs for every school, in every environment.
    from utils.auth import db
    tenant_tables = [t for t in db.metadata.sorted_tables if t.name not in PLATFORM_TABLE_NAMES]
    sync_missing_columns(engine, tenant_tables)
    from utils.people_profile import StaffBankAccount
    from utils.rolePermissionManagement import RBACSchoolSessionTimeout

    RBACSchoolSessionTimeout.__table__.create(bind=engine, checkfirst=True)
    StaffBankAccount.__table__.create(bind=engine, checkfirst=True)


# ----------------------------------------------------------------- 5. school provisioning

# Database names come from tenant_routing (e.g. edu_sch_abc123). Oracle user = upper-case name.
DATABASE_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
TABLESPACE_RE = re.compile(r"^[A-Z][A-Z0-9_]{0,29}$")

SCHOOL_PRIVILEGES = (
    "CREATE SESSION",
    "CREATE TABLE",
    "CREATE VIEW",
    "CREATE SEQUENCE",
    "CREATE TRIGGER",
    "CREATE PROCEDURE",
)

_UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ"
_LOWER = "abcdefghijkmnpqrstuvwxyz"
_DIGIT = "23456789"
_SYMBOL = "#_-+="


class ProvisioningError(AppError):
    """Safe to show to the developer. Messages never contain a password or SQL."""

    status = 500
    code = "provisioning_failed"
    message = "The school database could not be created. Check the server log for details."


def username_for_database(database_name):
    name = (database_name or "").strip().lower()
    if not DATABASE_NAME_RE.match(name):
        raise ProvisioningError(f"Invalid school database name: {database_name!r}")
    return name.upper()


def generate_password(length=24):
    """Random password with all four character classes. Avoids quotes, spaces and '@'."""
    alphabet = _UPPER + _LOWER + _DIGIT + _SYMBOL
    rng = secrets.SystemRandom()
    while True:
        chars = [secrets.choice(_UPPER), secrets.choice(_LOWER),
                 secrets.choice(_DIGIT), secrets.choice(_SYMBOL)]
        chars += [secrets.choice(alphabet) for _ in range(length - 4)]
        rng.shuffle(chars)
        pwd = "".join(chars)
        if pwd[0].isalpha():
            return pwd


def tablespace_name():
    ts = (os.getenv("ORACLE_TABLESPACE") or "DATA").strip().upper()
    if not TABLESPACE_RE.match(ts):
        raise ProvisioningError("ORACLE_TABLESPACE is not a valid name")
    return ts


@retry_transient()
def connect_admin():
    import oracledb

    user, password = admin_user()
    return oracledb.connect(**driver_kwargs(user, password))


@retry_transient()
def connect_school(username, password):
    import oracledb

    return oracledb.connect(**driver_kwargs(username, password))


def split_sql_statements(text):
    """Split the DDL into statements. Plain statements end with ';'; triggers end with a '/' line."""
    statements, buf, in_plsql = [], [], False
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        if stripped.upper().startswith("CREATE OR REPLACE TRIGGER"):
            in_plsql = True
        if in_plsql:
            if stripped == "/":
                statements.append("\n".join(buf).rstrip().rstrip(";"))
                buf, in_plsql = [], False
            else:
                buf.append(line)
            continue
        buf.append(line)
        if stripped.endswith(";"):
            statements.append("\n".join(buf).rstrip()[:-1])
            buf = []
    if "\n".join(buf).strip():
        raise ProvisioningError("DDL ends with an unterminated statement")
    return [s for s in statements if s.strip()]


def account_exists(admin_conn, username):
    with admin_conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM all_users WHERE username = :u", u=username)
        return cur.fetchone()[0] > 0


def create_school_account(admin_conn, username, password):
    if account_exists(admin_conn, username):
        raise ProvisioningError(f"Oracle user {username} already exists")
    if '"' in password or len(password) < 16:
        raise ProvisioningError("Generated password failed the safety check")
    ts = tablespace_name()
    with admin_conn.cursor() as cur:
        cur.execute(
            f'CREATE USER {username} IDENTIFIED BY "{password}" '
            f"DEFAULT TABLESPACE {ts} QUOTA UNLIMITED ON {ts}"
        )
        for privilege in SCHOOL_PRIVILEGES:
            cur.execute(f"GRANT {privilege} TO {username}")
    admin_conn.commit()


def apply_school_schema(username, password, ddl_path):
    with open(ddl_path, encoding="utf-8") as fh:
        statements = split_sql_statements(fh.read())
    import time as _time

    started = _time.perf_counter()
    conn = connect_school(username, password)
    try:
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)
        conn.commit()
        logger.info("Applied %d schema statements in %.1fs", len(statements), _time.perf_counter() - started)
    finally:
        conn.close()
    return len(statements)


def drop_school_account(username):
    """Only for undoing a failed provisioning, or deleting an archived school. Never a public API."""
    admin = connect_admin()
    try:
        if account_exists(admin, username):
            with admin.cursor() as cur:
                cur.execute(f"DROP USER {username} CASCADE")
            admin.commit()
    finally:
        admin.close()


def provision_school(database_name, ddl_path, store):
    """store(username, password) saves the encrypted credentials. Returns the Oracle username."""
    username = username_for_database(database_name)
    password = generate_password()
    admin = connect_admin()
    created = False
    try:
        if account_exists(admin, username):
            raise ProvisioningError(f"Oracle user {username} already exists; not touching it")
        created = True  # from here on a failure may leave a half-made user to clean up
        create_school_account(admin, username, password)
        apply_school_schema(username, password, ddl_path)
        store(username, password)
        return username
    except Exception as exc:
        logger.exception("Oracle provisioning failed for %s", database_name)
        if created:
            try:
                with admin.cursor() as cur:
                    cur.execute(f"DROP USER {username} CASCADE")
                admin.commit()
            except Exception:
                logger.exception("Could not roll back Oracle user %s", username)
        if isinstance(exc, ProvisioningError):
            raise
        _, _, message, _ = translate_db_error(exc)
        raise ProvisioningError(message) from exc
    finally:
        admin.close()


def school_connect(username, password):
    """(URL, connect_args) for a school's SQLAlchemy engine."""
    return sqlalchemy_url(username, password)


def encrypt_password(password):
    from utils import secret_box
    return secret_box.encrypt(password, key_env=secret_box.DB_CREDENTIAL_KEY_ENV)


def decrypt_password(token):
    from utils import secret_box
    return secret_box.decrypt(token, key_env=secret_box.DB_CREDENTIAL_KEY_ENV)


def reveal_school_credentials(row, actor, audit):
    """Developer reveals one school's password. audit(actor, action, school_id) writes the log entry."""
    try:
        password = decrypt_password(row.password_encrypted)
    except Exception as exc:
        logger.exception("Stored Oracle password for school %s could not be decrypted", row.school_id)
        raise AppError(
            "The stored database password could not be decrypted. Check DB_CREDENTIAL_ENCRYPTION_KEY.",
            status=500, code="credential_decrypt_failed",
        ) from exc
    audit(actor, "oracle_credentials.revealed", row.school_id)
    return {
        "school_id": row.school_id,
        "database_name": row.database_name,
        "oracle_username": row.oracle_username,
        "oracle_dsn": os.getenv("ORACLE_DSN"),
        "oracle_password": password,
    }
