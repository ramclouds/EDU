"""Pure tests for per-school database connections. No database or network needed.

Run from the backend folder:  python tests/test_db_connections.py
"""
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "db_policy", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "utils", "db_policy.py")
)
P = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(P)

PEM = "-----BEGIN CERTIFICATE-----\nMIIBszCCAVmgAwIBAgIUZ\n-----END CERTIFICATE-----\n"


def good(**overrides):
    data = {
        "network": "public",
        "host": "db.school-a.example.org",
        "port": 3306,
        "database_name": "school_a_db",
        "username": "edu_app",
        "password": "s3cret!",
        "ssl_mode": "VERIFY_IDENTITY",
        "ca_pem": PEM,
        "consent_name": "Asha Rao",
        "consent_reference": "CONSENT-2026-014",
        "consent_confirmed": True,
    }
    data.update(overrides)
    return data


def raises(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except P.ConnectionSettingsError:
        return True
    return False


def test_host_accepts_names_and_ips():
    assert P.clean_host("DB.Example.org.") == "db.example.org"
    assert P.clean_host("10.0.0.5") == "10.0.0.5"
    assert P.clean_host("2001:db8::1") == "2001:db8::1"


def test_host_rejects_urls_paths_ports_and_junk():
    for bad in ("", "http://db.example.org", "db.example.org/x", "user@db", "db.example.org:3306",
                "-bad.example", "has space.example", "a" * 300):
        assert raises(P.clean_host, bad), bad


def test_port_range():
    assert P.clean_port("") == 3306
    assert P.clean_port("5432") == 5432
    assert raises(P.clean_port, "0")
    assert raises(P.clean_port, "70000")
    assert raises(P.clean_port, "abc")


def test_valid_public_settings_pass():
    out = P.validate_settings(good())
    assert out["network"] == "public" and out["password"] == "s3cret!" and out["ca_pem"]


def test_auto_is_accepted_as_network_input():
    assert P.validate_settings(good(network="auto"))["network"] == "auto"


def test_public_must_verify_tls():
    assert raises(P.validate_settings, good(ssl_mode="DISABLED"))
    assert raises(P.validate_settings, good(ssl_mode="REQUIRED"))


def test_private_may_disable_tls_but_no_ca_needed_then():
    out = P.validate_settings(good(network="private", ssl_mode="DISABLED", ca_pem="", host="10.1.2.3"))
    assert out["ssl_mode"] == "DISABLED" and out["ca_pem"] is None


def test_ca_certificate_is_optional_but_must_be_pem_when_given():
    out = P.validate_settings(good(ca_pem=""))  # verified against the standard trusted CAs
    assert out["ca_pem"] is None and out["ssl_mode"] == "VERIFY_IDENTITY"
    assert raises(P.validate_settings, good(ca_pem="not a certificate"))


def test_password_is_optional_and_empty_means_no_change_on_update():
    out = P.validate_settings(good(password=""))            # some servers have no password
    assert out["password"] is None
    out = P.validate_settings(good(password=""), existing_has_password=True)
    assert out["password"] is None                          # keep the saved one


def test_consent_is_optional_but_never_partial():
    empty = P.validate_settings(good(consent_name="", consent_reference="", consent_confirmed=False))
    assert empty["consent_given"] is False and empty["consent_name"] is None
    # a partial consent would be a half-finished record, so it is refused
    assert raises(P.validate_settings, good(consent_name=""))
    assert raises(P.validate_settings, good(consent_reference="x"))
    # a complete consent must be confirmed
    assert raises(P.validate_settings, good(consent_confirmed=False))


def test_only_host_and_database_are_required_user_and_password_optional():
    out = P.validate_settings({
        "host": "db.school.example.org",
        "database_name": "school_db",
        "username": "edu_app",
        "password": "s3cret!",
    })
    assert out["network"] == "auto"            # decided from the address
    assert out["ssl_mode"] == "VERIFY_IDENTITY"  # verified by default
    assert out["ca_pem"] is None
    assert out["consent_given"] is False and out["comment"] is None and out["compressed"] is False
    for missing in ("host", "database_name"):
        data = {"host": "h.example.org", "database_name": "d", "username": "u", "password": "p"}
        data[missing] = ""
        assert raises(P.validate_settings, data), missing
    # user and password may be left empty
    out = P.validate_settings({"host": "h.example.org", "database_name": "d"})
    assert out["username"] == "" and out["password"] is None
    # a user name that is given must still be valid
    assert raises(P.validate_settings, {"host": "h.example.org", "database_name": "d", "username": "bad user!"})


def test_classify_network_from_the_address():
    assert P.classify_network(["10.0.0.5"]) == "private"
    assert P.classify_network(["192.168.1.10", "10.1.1.1"]) == "private"
    assert P.classify_network(["8.8.8.8"]) == "public"
    assert raises(P.classify_network, ["8.8.8.8", "10.0.0.5"])  # mixed: ambiguous, refused
    assert raises(P.classify_network, ["100.64.0.1"])            # carrier-grade NAT: neither
    assert raises(P.classify_network, ["127.0.0.1"])             # loopback, not allowed
    assert P.classify_network(["127.0.0.1"], allow_loopback=True) == "private"
    assert raises(P.classify_network, [])


def test_public_host_can_never_be_unverified():
    P.enforce_network_tls("private", "DISABLED")
    P.enforce_network_tls("public", "VERIFY_CA")
    assert raises(P.enforce_network_tls, "public", "DISABLED")


def test_database_and_user_names():
    assert raises(P.validate_settings, good(database_name="school-a; drop"))
    assert raises(P.validate_settings, good(database_name=""))
    assert raises(P.validate_settings, good(username="bad user"))


def test_network_must_be_known():
    assert raises(P.validate_settings, good(network="intranet"))


def test_public_addresses_only_on_public_network():
    P.check_addresses("public", ["8.8.8.8"])
    assert raises(P.check_addresses, "public", ["10.0.0.5"])
    assert raises(P.check_addresses, "public", ["192.168.1.10"])
    assert raises(P.check_addresses, "public", ["100.64.0.1"])  # carrier-grade NAT is not public


def test_private_addresses_only_on_private_network():
    P.check_addresses("private", ["10.0.0.5"])
    P.check_addresses("private", ["192.168.1.10"])
    assert raises(P.check_addresses, "private", ["8.8.8.8"])


def test_loopback_and_unspecified_always_refused_unless_dev_flag():
    assert raises(P.check_addresses, "private", ["127.0.0.1"])
    assert raises(P.check_addresses, "public", ["127.0.0.1"])
    P.check_addresses("private", ["127.0.0.1"], allow_loopback=True)
    assert raises(P.check_addresses, "private", ["0.0.0.0"], allow_loopback=True)
    assert raises(P.check_addresses, "private", ["224.0.0.1"])


def test_every_resolved_address_must_match():
    # one private address among public ones is still refused
    assert raises(P.check_addresses, "public", ["8.8.8.8", "10.0.0.5"])


def test_no_addresses_refused():
    assert raises(P.check_addresses, "public", [])


def test_tls_connect_args_map_each_mode():
    assert P.ssl_connect_args("DISABLED", None) == {}
    args = P.ssl_connect_args("VERIFY_CA", "/tmp/ca.pem")
    assert args["ssl"] == {"ca": "/tmp/ca.pem"} and args["ssl_verify_cert"] is True
    assert "ssl_verify_identity" not in args
    assert P.ssl_connect_args("VERIFY_IDENTITY", "/tmp/ca.pem")["ssl_verify_identity"] is True
    assert raises(P.ssl_connect_args, "VERIFY_CA", None)


def test_fingerprint_changes_with_any_connection_detail():
    base = {"mode": "external", "network": "public", "host": "h", "port": 3306, "database_name": "d",
            "username": "u", "ssl_mode": "VERIFY_CA", "password_enc": "p", "ca_pem_enc": "c"}
    same = dict(base)
    assert P.fingerprint(base) == P.fingerprint(same)
    for key, value in (("host", "h2"), ("port", 3307), ("password_enc", "p2"), ("ca_pem_enc", "c2")):
        changed = dict(base, **{key: value})
        assert P.fingerprint(changed) != P.fingerprint(base), key


def test_stale_detection():
    now = datetime(2026, 11, 19, 12, 0, 0)
    assert P.migration_is_stale("running", now - timedelta(minutes=11), now) is True
    assert P.migration_is_stale("running", now - timedelta(minutes=2), now) is False
    assert P.migration_is_stale("running", None, now) is True
    assert P.migration_is_stale("done", now - timedelta(days=3), now) is False


def test_row_counts_must_match():
    assert P.compare_counts({"a": 3, "b": 0}, {"a": 3, "b": 0}) == []
    problems = P.compare_counts({"a": 3, "b": 2}, {"a": 2})
    assert any("a: 2 rows copied, 3 expected" in p for p in problems)
    assert any("b: missing" in p for p in problems)


def test_errors_never_leak_the_password_or_a_connection_string():
    class Fake(Exception):
        pass
    message = P.sanitize_error(Fake("access denied for user with s3cret! via mysql+pymysql://u:s3cret!@h/db"),
                               secrets=["s3cret!"])
    assert "s3cret!" not in message
    assert "mysql+pymysql://u" not in message
    assert len(P.sanitize_error(Fake("x" * 2000))) <= 400


def test_serialized_settings_never_include_secrets():
    class Row:
        network, host, port, database_name, username, ssl_mode = "public", "h", 3306, "d", "u", "VERIFY_CA"
        password_enc = "gAAAA-secret-token"
        ca_pem_enc = "gAAAA-ca-token"
        compressed = True
        comment = "Main campus server"
    out = P.serialize_settings(Row)
    text = repr(out)
    assert "gAAAA" not in text
    assert out["has_password"] is True and out["has_ca"] is True
    assert out["compressed"] is True and out["comment"] == "Main campus server"


def test_comment_and_compressed_are_optional_and_checked():
    out = P.validate_settings(good())
    assert out["compressed"] is False and out["comment"] is None
    out = P.validate_settings(good(compressed=True, comment="  Fee server  "))
    assert out["compressed"] is True and out["comment"] == "Fee server"
    assert raises(P.validate_settings, good(comment="x" * 256))


def test_fingerprint_changes_when_compression_changes():
    base = {"mode": "external", "network": "public", "host": "h", "port": 3306, "database_name": "d",
            "username": "u", "ssl_mode": "VERIFY_CA", "password_enc": "p", "ca_pem_enc": "c", "compressed": False}
    assert P.fingerprint(base) != P.fingerprint(dict(base, compressed=True))


class _FakeOrig(Exception):
    def __init__(self, code, text):
        super().__init__(code, text)


class _FakeDbError(Exception):
    def __init__(self, orig):
        super().__init__(str(orig))
        self.orig = orig


def test_only_a_missing_table_is_tolerated():
    assert P.is_missing_table_error(_FakeDbError(_FakeOrig(1146, "Table 'x' doesn't exist"))) is True
    # a dropped connection or access problem must still surface, never be read as "no schools"
    assert P.is_missing_table_error(_FakeDbError(_FakeOrig(2003, "Can't connect to MySQL server"))) is False
    assert P.is_missing_table_error(_FakeDbError(_FakeOrig(1045, "Access denied"))) is False


def test_rds_certificate_failure_explains_the_bundle():
    msg = ("(2003, \"Can't connect to MySQL server on 'x.rds.amazonaws.com' ([SSL: CERTIFICATE_VERIFY_FAILED] "
           "certificate verify failed: self-signed certificate in certificate chain)\")")
    hint = P.explain_failure(msg)
    assert "CA bundle" in hint and "truststore.pki.rds.amazonaws.com" in hint


def test_common_failures_get_a_next_step():
    assert "password" in P.explain_failure("(1045, \"Access denied for user\")")
    assert "does not exist" in P.explain_failure("(1049, \"Unknown database 'x'\")")
    assert "firewall" in P.explain_failure("(2003, \"Can't connect to MySQL server\")")
    assert P.explain_failure("something unexpected") is None
    assert P.CA_MAX_BYTES >= 512 * 1024  # full provider bundles must fit


if __name__ == "__main__":
    passed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            passed += 1
    print(f"{passed} database connection tests passed")
