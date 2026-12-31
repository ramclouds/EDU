# Per-school database connections ("bring your own database").
#
# By default a school's data lives in its own database on the platform server.
# A school that needs its data on its own database server can connect one here.
#
# Lifecycle (developer dashboard, per school):
#   1. save     - host, port, database, user, password (encrypted), CA certificate,
#                 network (public or private), and the school's written consent.
#   2. test     - resolves the host, checks it against the network policy, connects
#                 over the chosen TLS mode, and checks privileges and the server.
#   3. initialize - creates the school's tables on the target database (never drops).
#   4. migrate  - "move": copies every row, verifies row counts, then switches the
#                 school to the new database. "use_existing": switches only, when the
#                 target already holds this school's data.
#   5. revert   - switches the school back to the platform database.
#
# While a move is running the school is locked: tenant requests get 503 until it
# finishes, so no write can be lost between the copy and the switch.
#
# Rules that matter for privacy:
#   * Credentials are encrypted with DB_CREDENTIAL_ENCRYPTION_KEY, never stored in
#     plain text, and never returned by the API (only "has password" is shown).
#   * Every change and every test is written to the developer audit log, without
#     any secret in the entry.
#   * TLS is always verified (VERIFY_CA or VERIFY_IDENTITY) with the school's CA
#     certificate. Plain connections are allowed only on a private network.
#   * "public" hosts must resolve to global addresses, "private" hosts to private
#     addresses. A mislabelled host is refused, so the public mode cannot be used to
#     probe internal networks.

import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import ssl
import tempfile
import threading
import time
from datetime import datetime, timedelta

import sqlalchemy as sa
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, make_url

from utils import secret_box
from utils.auth import db

logger = logging.getLogger(__name__)

KEY_ENV = secret_box.DB_CREDENTIAL_KEY_ENV

from utils.db_policy import (
    BATCH_ROWS,
    CA_MAX_BYTES,
    CA_RE,
    CONNECT_TIMEOUT_SECONDS,
    ConnectionSettingsError,
    NETWORK_AUTO,
    SSL_MODES_ALL,
    classify_network,
    enforce_network_tls,
    is_missing_table_error,
    optional_text,
    DB_NAME_RE,
    HOST_RE,
    MIGRATION_DONE,
    MIGRATION_FAILED,
    MIGRATION_IDLE,
    MIGRATION_RUNNING,
    MIGRATION_STALE_SECONDS,
    MODES,
    MODE_EXTERNAL,
    MODE_PLATFORM,
    NETWORKS,
    NETWORK_PRIVATE,
    NETWORK_PUBLIC,
    SSL_DISABLED,
    SSL_MODES_PRIVATE,
    SSL_MODES_PUBLIC,
    SSL_VERIFY_CA,
    SSL_VERIFY_IDENTITY,
    STATUS_INITIALIZED,
    STATUS_NOT_CONFIGURED,
    STATUS_TESTED,
    STATUS_TEST_FAILED,
    STATUS_UNTESTED,
    USER_RE,
    check_addresses,
    clean_host,
    clean_port,
    clean_text,
    compare_counts,
    fingerprint,
    migration_is_stale,
    explain_failure,
    sanitize_error,
    serialize_settings,
    ssl_connect_args,
    validate_settings,
)

# =========================================================================
# Model (platform database only)
# =========================================================================
class SchoolDbConnection(db.Model):
    __tablename__ = "school_db_connections"

    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(
        db.Integer, db.ForeignKey("schools.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    mode = db.Column(db.String(10), nullable=False, default=MODE_PLATFORM)
    network = db.Column(db.String(10))
    host = db.Column(db.String(253))
    port = db.Column(db.Integer, default=3306)
    database_name = db.Column(db.String(64))
    username = db.Column(db.String(80))
    password_enc = db.Column(db.String(4000))
    ca_pem_enc = db.Column(db.String(4000))
    ssl_mode = db.Column(db.String(20))
    compressed = db.Column(db.Boolean, nullable=False, default=False)
    comment = db.Column(db.String(255))

    status = db.Column(db.String(20), nullable=False, default=STATUS_NOT_CONFIGURED)
    status_message = db.Column(db.String(500))
    tested_at = db.Column(db.DateTime)
    latency_ms = db.Column(db.Integer)
    server_version = db.Column(db.String(80))

    consent_name = db.Column(db.String(120))
    consent_reference = db.Column(db.String(120))
    consent_confirmed_at = db.Column(db.DateTime)
    consent_recorded_by = db.Column(db.String(60))

    settings_changed_at = db.Column(db.DateTime)
    activated_at = db.Column(db.DateTime)

    migration_state = db.Column(db.String(12), nullable=False, default=MIGRATION_IDLE)
    migration_progress = db.Column(db.String(4000))
    migration_error = db.Column(db.String(4000))
    migration_started_at = db.Column(db.DateTime)
    migration_heartbeat_at = db.Column(db.DateTime)
    migration_finished_at = db.Column(db.DateTime)
    migration_started_by = db.Column(db.String(60))

    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


# =========================================================================
# Engines and the network (used by the tests and the copy job)
# =========================================================================
_ca_lock = threading.Lock()
_ca_dir = None


def _ca_file(pem):
    """Write the CA certificate to a private file, once per certificate."""
    global _ca_dir
    with _ca_lock:
        if _ca_dir is None:
            _ca_dir = tempfile.mkdtemp(prefix="dbca-")
            os.chmod(_ca_dir, 0o700)
        name = hashlib.sha256(pem.encode("utf-8")).hexdigest()[:24] + ".pem"
        path = os.path.join(_ca_dir, name)
        if not os.path.exists(path):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as handle:
                handle.write(pem)
        return path


def resolve_addresses(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise ConnectionSettingsError("The host name could not be resolved. Check the spelling and DNS.")
    seen = []
    for info in infos:
        address = info[4][0]
        if address not in seen:
            seen.append(address)
    return seen


def system_ca_file():
    """The server's standard trusted CA bundle. Used when no CA certificate is given, so
    the server's certificate is still verified (never skipped silently)."""
    try:
        import certifi
        path = certifi.where()
    except ImportError:
        path = ssl.get_default_verify_paths().cafile
    if not path or not os.path.exists(path):
        raise ConnectionSettingsError(
            "No trusted CA bundle is available on this server. Paste the school's CA certificate."
        )
    return path


def resolve_network_mode(host, port, requested, ssl_mode, allow_loopback=None):
    """Resolve the network for a host and check it. Returns "public" or "private".

    "auto" is decided from the address. An explicit choice must match the address.
    """
    allow = loopback_allowed() if allow_loopback is None else allow_loopback
    addresses = resolve_addresses(host, port)
    if requested == NETWORK_AUTO:
        network = classify_network(addresses, allow_loopback=allow)
    else:
        check_addresses(requested, addresses, allow_loopback=allow)
        network = requested
    enforce_network_tls(network, ssl_mode)
    return network


def loopback_allowed():
    return os.getenv("DB_ALLOW_LOOPBACK", "").strip() == "1"  # local development only


def _driver_name():
    from flask import current_app
    return make_url(current_app.config["SQLALCHEMY_DATABASE_URI"]).drivername


def open_engine(conn, password, ca_pem):
    """Engine for a school's external database. The caller disposes it."""
    ssl_mode_value = conn["ssl_mode"] if isinstance(conn, dict) else conn.ssl_mode
    if ca_pem:
        ca_path = _ca_file(ca_pem)
    elif ssl_mode_value != SSL_DISABLED:
        ca_path = system_ca_file()  # verified against the standard trusted CAs
    else:
        ca_path = None
    url = URL.create(
        drivername=_driver_name(),
        username=(conn["username"] if isinstance(conn, dict) else conn.username) or None,
        password=password,
        host=conn["host"] if isinstance(conn, dict) else conn.host,
        port=conn["port"] if isinstance(conn, dict) else conn.port,
        database=conn["database_name"] if isinstance(conn, dict) else conn.database_name,
    )
    ssl_mode = conn["ssl_mode"] if isinstance(conn, dict) else conn.ssl_mode
    compressed = bool(conn.get("compressed", False)) if isinstance(conn, dict) else bool(conn.compressed)
    args = ssl_connect_args(ssl_mode, ca_path)
    if compressed:
        # Compressed client/server protocol, as in HeidiSQL's "Compressed client/server protocol".
        args["compress"] = True
    args.update({
        "connect_timeout": CONNECT_TIMEOUT_SECONDS,
        "read_timeout": 120,
        "write_timeout": 120,
    })
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=1800,
        pool_size=2,
        max_overflow=2,
        connect_args=args,
    )


def _decrypt_password(conn):
    # No saved password is a valid setting: the server may not require one.
    return secret_box.decrypt(conn.password_enc, key_env=KEY_ENV) if conn.password_enc else None


def _decrypt_ca(conn):
    return secret_box.decrypt(conn.ca_pem_enc, key_env=KEY_ENV) if conn.ca_pem_enc else None


def _engine_for_row(conn):
    return open_engine(
        {
            "host": conn.host, "port": conn.port or 3306, "username": conn.username,
            "database_name": conn.database_name, "ssl_mode": conn.ssl_mode, "compressed": bool(conn.compressed),
        },
        _decrypt_password(conn),
        _decrypt_ca(conn),
    )


def run_test(conn, password, ca_pem, allow_loopback=None):
    """Run every check against the target database. Returns a report dict.

    Never raises for a failed check: failures are returned in the report.
    """
    allow_loopback = loopback_allowed() if allow_loopback is None else allow_loopback
    steps = []
    report = {"ok": False, "steps": steps, "latency_ms": None, "server_version": None}

    def step(name, ok, detail=""):
        steps.append({"name": name, "ok": ok, "detail": detail})
        return ok

    try:
        addresses = resolve_addresses(conn.host, conn.port or 3306)
        step("Resolve host", True, ", ".join(addresses))
    except ConnectionSettingsError as exc:
        step("Resolve host", False, str(exc))
        return report

    try:
        if conn.network == NETWORK_AUTO:
            network = classify_network(addresses, allow_loopback=allow_loopback)
        else:
            check_addresses(conn.network, addresses, allow_loopback=allow_loopback)
            network = conn.network
        enforce_network_tls(network, conn.ssl_mode)
        report["network"] = network
        step("Network policy", True, f"{network} network")
    except ConnectionSettingsError as exc:
        step("Network policy", False, str(exc))
        return report

    engine = None
    try:
        engine = open_engine(
            {
                "host": conn.host, "port": conn.port or 3306, "username": conn.username,
                "database_name": conn.database_name, "ssl_mode": conn.ssl_mode, "compressed": bool(conn.compressed),
            },
            password,
            ca_pem,
        )
        started = time.monotonic()
        with engine.connect() as c:
            version = c.execute(text("SELECT VERSION()")).scalar()
            latency = int((time.monotonic() - started) * 1000)
        report["latency_ms"] = latency
        report["server_version"] = str(version)[:80] if version else None
        no_password = "" if password else ", no password set"
        step("Connect and authenticate", True, f"{conn.ssl_mode}, {latency} ms{no_password}")

        probe = f"edu_probe_{os.urandom(4).hex()}"
        with engine.begin() as c:
            c.execute(text(f"CREATE TABLE `{probe}` (id INT)"))
            c.execute(text(f"DROP TABLE `{probe}`"))
        step("Create and drop tables (needed for setup and copy)", True)

        tables = set(sa.inspect(engine).get_table_names())
        step("Database found", True, f"{len(tables)} table(s) present")
        report["table_count"] = len(tables)
        report["has_school_data"] = "schools" in tables
        report["ok"] = True
    except ConnectionSettingsError as exc:
        step("Connect and authenticate", False, str(exc))
    except Exception as exc:  # driver errors: report them, never crash the request
        logger.warning("Database test failed for host %s: %s", conn.host, exc.__class__.__name__)
        message = sanitize_error(exc, secrets=[password])
        hint = explain_failure(message)
        step("Connect and authenticate", False, f"{message}. {hint}" if hint else message)
    finally:
        if engine is not None:
            engine.dispose()
    return report


def initialize_tables(engine, school_snapshot):
    """Create the school's tables on the target. Adds what is missing, never drops."""
    from utils.tenant_routing import PLATFORM_ONLY_TABLES

    tables = [t for t in db.metadata.sorted_tables if t.name not in PLATFORM_ONLY_TABLES]
    existing = set(sa.inspect(engine).get_table_names())
    missing = [t.name for t in tables if t.name not in existing]
    db.metadata.create_all(bind=engine, tables=tables)
    return missing


def _count_rows(conn, table_name):
    return conn.execute(text(f"SELECT COUNT(*) FROM `{table_name}`")).scalar() or 0


def _tenant_tables():
    from utils.tenant_routing import PLATFORM_ONLY_TABLES
    return [t for t in db.metadata.sorted_tables if t.name not in PLATFORM_ONLY_TABLES]


def check_target_is_empty(target, school_id):
    """Refuse a move onto a database that already has data, so nothing is overwritten."""
    filled = []
    with target.connect() as c:
        for table in _tenant_tables():
            count = _count_rows(c, table.name)
            if table.name == "schools":
                if count > 1 or (count == 1 and c.execute(
                        text("SELECT id FROM schools")).scalar() != school_id):
                    filled.append("schools")
            elif count:
                filled.append(table.name)
    return filled


def copy_school_data(source, target, school_id, progress=None, heartbeat=None):
    """Copy every tenant table from source to target, then verify the row counts.

    Rows are streamed in batches. Foreign key checks are off during the copy so table
    order does not matter. progress(table, copied, total) and heartbeat() are optional
    callbacks used to report progress.
    """
    tables = _tenant_tables()
    source_counts = {}
    with source.connect() as s:
        for table in tables:
            source_counts[table.name] = _count_rows(s, table.name)

    with target.connect() as t:
        t.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        try:
            # The school row was created at initialize time; replace it with the source copy.
            if any(tbl.name == "schools" for tbl in tables):
                t.execute(text("DELETE FROM schools WHERE id = :sid"), {"sid": school_id})
            t.commit()

            for table in tables:
                total = source_counts.get(table.name, 0)
                copied = 0
                if total == 0:
                    continue
                with source.connect() as s:
                    result = s.execution_options(stream_results=True).execute(sa.select(table))
                    batch = []
                    for row in result:
                        batch.append(dict(row._mapping))
                        if len(batch) >= BATCH_ROWS:
                            t.execute(table.insert(), batch)
                            t.commit()
                            copied += len(batch)
                            batch = []
                            if progress:
                                progress(table.name, copied, total)
                            if heartbeat:
                                heartbeat()
                    if batch:
                        t.execute(table.insert(), batch)
                        t.commit()
                        copied += len(batch)
                        if progress:
                            progress(table.name, copied, total)
        finally:
            t.execute(text("SET FOREIGN_KEY_CHECKS=1"))
            t.commit()

    with target.connect() as t:
        target_counts = {table.name: _count_rows(t, table.name) for table in tables}
    problems = compare_counts(source_counts, target_counts)
    if problems:
        raise RuntimeError("Row counts do not match after the copy: " + "; ".join(problems[:5]))
    return source_counts


# =========================================================================
# Routing support: the active external connections, used by tenant_engine()
# =========================================================================
def _mysql_load_active_overrides():
    """{database_name: connection row as a dict} for schools now on their own database.

    Read from the platform database. Called by tenant_engine(), so it must not use
    the tenant session.
    """
    from sqlalchemy.orm import Session as PlainSession
    from utils.platform import School

    out = {}
    with PlainSession(db.engine, expire_on_commit=False) as plain:
        try:
            rows = (
                plain.query(SchoolDbConnection, School)
                .join(School, School.id == SchoolDbConnection.school_id)
                .filter(
                    SchoolDbConnection.mode == MODE_EXTERNAL,
                    (School.is_archived == False),
                    SchoolDbConnection.migration_state != MIGRATION_RUNNING,
                )
                .all()
            )
        except sa.exc.DBAPIError as exc:
            if not is_missing_table_error(exc):
                raise
            # Before the migration has run, no school can be on its own database yet.
            logger.warning("school_db_connections table is missing; run migrations_phase14")
            return {}
        for conn, school in rows:
            if not school.database_name:
                continue
            out[school.database_name] = {
                "school_id": school.id,
                "fingerprint": fingerprint({
                    "mode": conn.mode, "network": conn.network, "host": conn.host,
                    "port": conn.port, "database_name": conn.database_name,
                    "username": conn.username, "ssl_mode": conn.ssl_mode, "compressed": bool(conn.compressed),
                    "password_enc": conn.password_enc, "ca_pem_enc": conn.ca_pem_enc,
                }),
                "host": conn.host,
                "port": conn.port or 3306,
                "database_name": conn.database_name,
                "username": conn.username,
                "ssl_mode": conn.ssl_mode, "compressed": bool(conn.compressed),
                "password_enc": conn.password_enc,
                "ca_pem_enc": conn.ca_pem_enc,
            }
    return out


def _mysql_engine_from_override(override):
    password = (
        secret_box.decrypt(override["password_enc"], key_env=KEY_ENV)
        if override.get("password_enc") else None
    )
    ca = secret_box.decrypt(override["ca_pem_enc"], key_env=KEY_ENV) if override.get("ca_pem_enc") else None
    return open_engine(override, password, ca)


def school_is_migrating(school_id):
    from sqlalchemy.orm import Session as PlainSession
    with PlainSession(db.engine, expire_on_commit=False) as plain:
        try:
            row = plain.query(SchoolDbConnection.migration_state).filter_by(school_id=school_id).first()
        except sa.exc.DBAPIError as exc:
            if not is_missing_table_error(exc):
                raise
            return False
        return bool(row and row[0] == MIGRATION_RUNNING)


def ensure_connection_columns(engine):
    """Add the connection-option columns to an existing school_db_connections table.

    Additive only (defaulted or nullable). Used in development, so an older local
    database keeps working after an update. Production runs migrations_phase15 instead.
    Returns the list of columns it added.
    """
    inspector = sa.inspect(engine)
    if "school_db_connections" not in inspector.get_table_names():
        return []
    existing = {c["name"] for c in inspector.get_columns("school_db_connections")}
    wanted = {
        "compressed": "TINYINT(1) NOT NULL DEFAULT 0",
        "comment": "VARCHAR(255) NULL",
    }
    added = []
    with engine.begin() as conn:
        for name, ddl in wanted.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE school_db_connections ADD COLUMN {name} {ddl}"))
                added.append(name)
    return added


def prepare_school_database(engine, school_snapshot):
    """Create every tenant table on a new target and copy the school's own row into it.

    Used when a school is created on its own server. Adds tables; never drops.
    """
    from utils.platform import School
    initialize_tables(engine, None)
    columns = {c.name for c in School.__table__.columns}
    row = {k: v for k, v in school_snapshot.items() if k in columns}
    with engine.begin() as conn:
        exists = conn.execute(School.__table__.select().where(School.__table__.c.id == row["id"])).first()
        if exists is None:
            conn.execute(School.__table__.insert().values(**row))


def drop_tenant_tables(engine):
    """Undo a failed create on a school's own server. Only ever called on a database that
    was verified empty before we started, so nothing that was there before is removed."""
    db.metadata.drop_all(bind=engine, tables=_tenant_tables())


def load_active_overrides():
    """Bring-your-own-database is not ported to Oracle yet. Every school uses its Oracle account."""
    return {}


def engine_from_override(override):
    raise NotImplementedError("Bring-your-own-database is not available on Oracle yet.")
