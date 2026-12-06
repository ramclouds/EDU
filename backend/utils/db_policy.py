# Pure rules for per-school database connections. No database, no network, no Flask:
# everything here can be unit tested on its own. See utils/db_connections.py for the
# lifecycle and utils/db_connection_admin.py for the API.

import hashlib
import ipaddress
import re
from datetime import datetime  # noqa: F401  (used by callers that pass timestamps)


MODE_PLATFORM = "platform"
MODE_EXTERNAL = "external"
MODES = (MODE_PLATFORM, MODE_EXTERNAL)

NETWORK_PUBLIC = "public"
NETWORK_PRIVATE = "private"
NETWORKS = (NETWORK_PUBLIC, NETWORK_PRIVATE)
# What the form may send. "auto" is resolved from the host address before anything is saved.
NETWORK_AUTO = "auto"
NETWORK_INPUTS = (NETWORK_AUTO, NETWORK_PUBLIC, NETWORK_PRIVATE)

SSL_VERIFY_CA = "VERIFY_CA"
SSL_VERIFY_IDENTITY = "VERIFY_IDENTITY"
SSL_DISABLED = "DISABLED"
SSL_MODES_PUBLIC = (SSL_VERIFY_CA, SSL_VERIFY_IDENTITY)
SSL_MODES_PRIVATE = (SSL_VERIFY_CA, SSL_VERIFY_IDENTITY, SSL_DISABLED)
SSL_MODES_ALL = (SSL_VERIFY_CA, SSL_VERIFY_IDENTITY, SSL_DISABLED)

STATUS_NOT_CONFIGURED = "not_configured"
STATUS_UNTESTED = "untested"
STATUS_TEST_FAILED = "test_failed"
STATUS_TESTED = "tested"
STATUS_INITIALIZED = "initialized"

MIGRATION_IDLE = "idle"
MIGRATION_RUNNING = "running"
MIGRATION_DONE = "done"
MIGRATION_FAILED = "failed"

# A running move that has not reported progress for this long is stuck (its worker died).
MIGRATION_STALE_SECONDS = 600
BATCH_ROWS = 500
CA_MAX_BYTES = 1024 * 1024  # room for a full provider bundle, such as the Amazon RDS CA bundle
CONNECT_TIMEOUT_SECONDS = 8

HOST_RE = re.compile(
    r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)
DB_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,64}$")
USER_RE = re.compile(r"^[A-Za-z0-9_.@-]{1,80}$")
CA_RE = re.compile(r"-----BEGIN CERTIFICATE-----")


class ConnectionSettingsError(ValueError):
    """A setting is missing or breaks a rule. The message is safe to show the developer."""


# =========================================================================
# Pure rules (no database, no network) - unit tested
# =========================================================================
def clean_host(value):
    host = str(value or "").strip().lower().rstrip(".")
    if not host:
        raise ConnectionSettingsError("Host is required")
    if any(ch in host for ch in "/@ ") or "://" in host:
        raise ConnectionSettingsError(
            "Enter only the host name or IP address, without http://, a path, or user details"
        )
    if ":" in host:
        # bare IPv6 literal is allowed, host:port is not
        try:
            ipaddress.ip_address(host)
            return host
        except ValueError:
            raise ConnectionSettingsError("Enter the port in the Port field, not in the host")
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    if not HOST_RE.match(host):
        raise ConnectionSettingsError("Host name is not valid")
    return host


def clean_port(value):
    if value in (None, ""):
        return 3306
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise ConnectionSettingsError("Port must be a number")
    if not 1 <= port <= 65535:
        raise ConnectionSettingsError("Port must be between 1 and 65535")
    return port


def clean_text(value, label, min_len, max_len):
    text_value = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(text_value) < min_len:
        raise ConnectionSettingsError(f"{label} is required")
    if len(text_value) > max_len:
        raise ConnectionSettingsError(f"{label} must be at most {max_len} characters")
    return text_value


def optional_text(value, label, min_len, max_len):
    """None when left empty; otherwise the cleaned text, checked for length."""
    if str(value or "").strip() == "":
        return None
    return clean_text(value, label, min_len, max_len)


def validate_settings(data, existing_has_password=False):
    """Clean and check one set of connection settings.

    Only the host, the user, the password and the database name are required. Everything
    else has a safe default:
      * network: "auto" (decided from the host address, see classify_network)
      * TLS: verified (VERIFY_IDENTITY). Without a CA certificate, the server's
        certificate is checked against the server's standard trusted CAs.
      * consent: optional. If any consent field is filled, all of them must be, and the
        confirmation must be ticked, so an incomplete consent is never recorded.

    Returns a dict with the cleaned values. The password is returned only if given,
    so an update can leave the stored password alone.
    """
    network = str(data.get("network") or NETWORK_AUTO).strip().lower()
    if network not in NETWORK_INPUTS:
        raise ConnectionSettingsError("Network must be auto, public or private")

    host = clean_host(data.get("host"))
    port = clean_port(data.get("port"))

    database_name = str(data.get("database_name") or "").strip()
    if not DB_NAME_RE.match(database_name):
        raise ConnectionSettingsError(
            "Database name is required. Use only letters, digits and underscores (max 64)"
        )

    # The user name and password are optional: some servers, such as a local test database,
    # have none. When they are given they are checked; when empty they are sent as empty.
    username = str(data.get("username") or "").strip()
    if username and not USER_RE.match(username):
        raise ConnectionSettingsError("Database user name may contain only letters, digits and . _ @ - (max 80)")

    password = data.get("password")
    if password not in (None, ""):
        password = str(password)
        if len(password) > 512:
            raise ConnectionSettingsError("Password is too long")
    else:
        password = None  # no change when updating; no password at all when creating

    ssl_mode = str(data.get("ssl_mode") or SSL_VERIFY_IDENTITY).strip().upper()
    if ssl_mode not in SSL_MODES_ALL:
        raise ConnectionSettingsError("TLS mode must be VERIFY_IDENTITY, VERIFY_CA or DISABLED")
    if network == NETWORK_PUBLIC and ssl_mode == SSL_DISABLED:
        raise ConnectionSettingsError("A public host must use verified TLS")

    comment = str(data.get("comment") or "").strip()
    if len(comment) > 255:
        raise ConnectionSettingsError("Comment must be at most 255 characters")
    compressed = data.get("compressed")
    if compressed in (None, ""):
        compressed = False
    compressed = bool(compressed) if isinstance(compressed, bool) else str(compressed).lower() in ("1", "true", "yes", "on")

    # The CA certificate is optional. Without it, the server's certificate is verified
    # against the standard trusted CAs. Verification is never skipped silently.
    ca_pem = None
    if ssl_mode != SSL_DISABLED:
        ca_pem = str(data.get("ca_pem") or "").strip() or None
        if ca_pem:
            if len(ca_pem.encode("utf-8")) > CA_MAX_BYTES or not CA_RE.search(ca_pem):
                raise ConnectionSettingsError("CA certificate must be a PEM certificate")
    keep_ca = bool(data.get("keep_ca")) and not ca_pem

    # Consent is optional. A partial consent is refused, so the record is always complete.
    consent_name = optional_text(data.get("consent_name"), "Name of the school representative", 2, 120)
    consent_reference = optional_text(data.get("consent_reference"), "Consent reference", 2, 120)
    consent_given = consent_name is not None or consent_reference is not None
    if consent_given:
        if consent_name is None or consent_reference is None:
            raise ConnectionSettingsError(
                "Enter both the representative's name and the consent reference, or leave both empty"
            )
        if data.get("consent_confirmed") is not True:
            raise ConnectionSettingsError(
                "Confirm the school's consent, or leave the consent fields empty"
            )

    return {
        "network": network,
        "host": host,
        "port": port,
        "database_name": database_name,
        "username": username,
        "password": password,
        "ssl_mode": ssl_mode,
        "compressed": compressed,
        "comment": comment or None,
        "ca_pem": ca_pem,
        "keep_ca": keep_ca,
        "consent_name": consent_name,
        "consent_reference": consent_reference,
        "consent_given": consent_given,
    }


def classify_network(addresses, allow_loopback=False):
    """Decide "private" or "public" from the addresses a host resolves to.

    Refuses a host that resolves to a mix of public and private addresses, or to an
    address that is neither (carrier-grade NAT, reserved, multicast, unspecified).
    """
    if not addresses:
        raise ConnectionSettingsError("The host name did not resolve to any address")
    kinds = set()
    for raw in addresses:
        ip = ipaddress.ip_address(str(raw).split("%", 1)[0])
        if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
            raise ConnectionSettingsError(f"Address {ip} cannot be used for a database")
        if ip.is_loopback:
            if not allow_loopback:
                raise ConnectionSettingsError(
                    "The host points to this server (loopback). Use the database server's own address."
                )
            kinds.add("private")
        elif ip.is_private:
            kinds.add("private")
        elif ip.is_global:
            kinds.add("public")
        else:
            raise ConnectionSettingsError(
                f"Address {ip} is neither a public nor a private address. Check the host."
            )
    if len(kinds) > 1:
        raise ConnectionSettingsError(
            "The host resolves to both public and private addresses. Use a host name that resolves to one kind."
        )
    return kinds.pop()


def enforce_network_tls(network, ssl_mode):
    """A public host must always use verified TLS."""
    if network == NETWORK_PUBLIC and ssl_mode == SSL_DISABLED:
        raise ConnectionSettingsError("A public host must use verified TLS")

def check_addresses(network, addresses, allow_loopback=False):
    """Refuse any address that does not match the chosen network.

    addresses: IP address strings the host resolved to.
    """
    if not addresses:
        raise ConnectionSettingsError("The host name did not resolve to any address")
    for raw in addresses:
        ip = ipaddress.ip_address(str(raw).split("%", 1)[0])
        if ip.is_unspecified or ip.is_multicast or ip.is_reserved:
            raise ConnectionSettingsError(f"Address {ip} cannot be used for a database")
        if ip.is_loopback:
            if allow_loopback:
                continue
            raise ConnectionSettingsError(
                "The host points to this server (loopback). Use the database server's own address."
            )
        if network == NETWORK_PUBLIC and not ip.is_global:
            raise ConnectionSettingsError(
                f"Address {ip} is not a public address. Choose the private network option for it."
            )
        if network == NETWORK_PRIVATE and not ip.is_private:
            raise ConnectionSettingsError(
                f"Address {ip} is not a private address. Choose the public network option for it."
            )


def ssl_connect_args(ssl_mode, ca_path):
    """PyMySQL connection options for each TLS mode."""
    if ssl_mode == SSL_DISABLED:
        return {}
    if not ca_path:
        raise ConnectionSettingsError("A CA certificate is needed for verified TLS")
    args = {"ssl": {"ca": ca_path}, "ssl_verify_cert": True}
    if ssl_mode == SSL_VERIFY_IDENTITY:
        args["ssl_verify_identity"] = True
    return args


def fingerprint(conn):
    """Changes whenever anything that affects where or how we connect changes."""
    parts = [
        conn.get("mode"), conn.get("network"), conn.get("host"), str(conn.get("port")),
        conn.get("database_name"), conn.get("username"), conn.get("ssl_mode"),
        "z" if conn.get("compressed") else "p", conn.get("password_enc") or "", hashlib.sha256((conn.get("ca_pem_enc") or "").encode()).hexdigest(),
    ]
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()[:16]


def migration_is_stale(state, heartbeat, now, limit_seconds=MIGRATION_STALE_SECONDS):
    if state != MIGRATION_RUNNING:
        return False
    if heartbeat is None:
        return True
    return (now - heartbeat).total_seconds() > limit_seconds


def compare_counts(source, target):
    """Row counts per table, source vs target. Returns the mismatches as readable text."""
    problems = []
    for table, expected in sorted(source.items()):
        got = target.get(table)
        if got is None:
            problems.append(f"{table}: missing on the new database")
        elif got != expected:
            problems.append(f"{table}: {got} rows copied, {expected} expected")
    return problems


def sanitize_error(exc, secrets=()):
    """A short error for the developer, with no password or connection string in it."""
    message = str(getattr(exc, "orig", None) or exc) or exc.__class__.__name__
    for secret in secrets:
        if secret:
            message = message.replace(secret, "***")
    message = re.sub(r"mysql\+\w+://[^\s]+", "mysql://***", message)
    return message[:400]


def serialize_settings(conn):
    """Settings a developer may see. Never includes the password or the CA text."""
    return {
        "network": conn.network,
        "host": conn.host,
        "port": conn.port or 3306,
        "database_name": conn.database_name,
        "username": conn.username,
        "ssl_mode": conn.ssl_mode,
        "compressed": bool(conn.compressed),
        "comment": conn.comment or "",
        "has_password": bool(conn.password_enc),
        "has_ca": bool(conn.ca_pem_enc),
    }




MYSQL_UNKNOWN_TABLE = 1146


def is_missing_table_error(exc):
    """True only for "table does not exist". Any other database error must still surface,
    so a real outage is never mistaken for "no external schools"."""
    orig = getattr(exc, "orig", None) or exc
    args = getattr(orig, "args", None) or ()
    if args and args[0] == MYSQL_UNKNOWN_TABLE:
        return True
    return "doesn't exist" in str(exc).lower() and "table" in str(exc).lower()


RDS_BUNDLE_URL = "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem"


def explain_failure(message):
    """A plain-language next step for a failed connection, from the driver's message.

    Returns None when the message is not one we recognise. The driver message itself is
    always kept, so nothing is hidden from the developer.
    """
    text = (message or "").lower()
    if "certificate verify failed" in text or "certificate_verify_failed" in text:
        return (
            "The server's certificate is not trusted by the standard certificate authorities. "
            "Managed databases such as Amazon RDS sign their certificates with their own authority. "
            f"Download the CA bundle ({RDS_BUNDLE_URL} for RDS, or the regional bundle AWS publishes "
            "for your region) and paste the whole file into 'CA certificate (PEM)'. Keep 'Verify identity' selected."
        )
    if "doesn't match" in text or "hostname" in text and "match" in text:
        return (
            "The certificate does not match the host name you entered. Use the exact endpoint name "
            "shown in the database console, not an alias or an IP address."
        )
    if "access denied" in text or "(1045" in text:
        return (
            "The user name or password was refused, or this user may not connect from this network. "
            "Check the user and password, and the user's allowed host."
        )
    if "unknown database" in text or "(1049" in text:
        return "That database does not exist on the server. Create it first, or correct the database name."
    if "timed out" in text or "timeout" in text or "can't connect" in text or "(2003" in text:
        return (
            "The server did not answer. Check the host name and port, and that the database's firewall "
            "or security group allows connections from this application server."
        )
    if "ssl" in text and ("required" in text or "not supported" in text):
        return "The server requires an encrypted connection. Keep a TLS mode selected other than 'Disabled'."
    return None
