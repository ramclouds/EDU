"""Tests for utils/errors.py. Pure Python: no Flask, Oracle or SQLAlchemy needed.
Run from backend/:  python tests/test_errors.py
"""
import logging
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from utils import errors  # noqa: E402


class FakeDbError(Exception):
    """Stands in for oracledb / SQLAlchemy errors, which carry the ORA code in their text."""


def test_unique_violation_maps_to_409_without_sql():
    status, code, message, category = errors.translate_db_error(
        FakeDbError("ORA-00001: unique constraint (EDU_SCH_X.UQ_STUDENTS_EMAIL) violated")
    )
    assert (status, code, category) == (409, "duplicate_value", "constraint")
    assert "UQ_STUDENTS" not in message and "ORA-" not in message


def test_connectivity_is_transient_503():
    status, code, message, category = errors.translate_db_error(
        FakeDbError("DPY-6005: cannot connect to database. DPY-6000: Listener refused connection (ORA-12506)")
    )
    assert (status, code, category) == (503, "service_unavailable", "transient")


def test_auth_or_config_error_hides_detail():
    status, code, message, category = errors.translate_db_error(FakeDbError("ORA-01017: invalid username/password"))
    assert (status, category) == (503, "config")
    assert code == "database_config_error" and "invalid" not in message.lower()


def test_unknown_error_is_generic_500():
    status, code, message, category = errors.translate_db_error(FakeDbError("something odd happened"))
    assert (status, code, category) == (500, "database_error", "unknown")
    assert "something odd" not in message


def test_retry_recovers_after_transient_failures():
    calls = {"n": 0}

    @errors.retry_transient(attempts=3, delay_seconds=0)
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise FakeDbError("ORA-12541: TNS:no listener")
        return "ok"

    assert flaky() == "ok" and calls["n"] == 3


def test_retry_does_not_retry_permanent_errors():
    calls = {"n": 0}

    @errors.retry_transient(attempts=3, delay_seconds=0)
    def bad():
        calls["n"] += 1
        raise FakeDbError("ORA-00001: unique constraint violated")

    try:
        bad()
    except FakeDbError:
        pass
    assert calls["n"] == 1


def test_app_error_defaults_and_overrides():
    err = errors.ServiceUnavailable()
    assert err.status == 503 and err.code == "service_unavailable"
    custom = errors.AppError("Custom message", status=422, code="custom")
    assert (custom.status, custom.code, custom.message) == (422, "custom", "Custom message")


def test_redaction_masks_secrets_in_log_lines():
    f = errors.RedactFilter()
    record = logging.LogRecord("edu", logging.INFO, __file__, 1,
                               "connect user=ADMIN password=Sup3r-Secret token: abc123 ok", None, None)
    f.filter(record)
    out = record.getMessage()
    assert "Sup3r-Secret" not in out and "abc123" not in out
    assert "password=***" in out and "user=ADMIN" in out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
