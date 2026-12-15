"""Tests for the authenticator codes. Run: python tests/test_totp.py"""
import base64
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import totp  # noqa: E402

# RFC 6238 test secret ("12345678901234567890" in base32 form)
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode("ascii").rstrip("=")


def test_rfc6238_vector_six_digits():
    # RFC 6238, time 59 s: 8-digit code 94287082, so the 6-digit form is 287082
    assert totp.verify(RFC_SECRET, "287082", now=59) == 1


def test_wrong_code_is_refused():
    assert totp.verify(RFC_SECRET, "000000", now=59) is None


def test_code_cannot_be_used_twice():
    step = totp.verify(RFC_SECRET, "287082", now=59)
    assert step == 1
    assert totp.verify(RFC_SECRET, "287082", last_counter=step, now=59) is None


def test_clock_drift_of_one_step_is_accepted():
    # the code for time 59 is still accepted at time 89 (one step later)
    assert totp.verify(RFC_SECRET, "287082", now=89) == 1


def test_provisioning_link_has_the_expected_parts():
    uri = totp.provisioning_uri("ABC", "ali@school.org", issuer="Ramclouds LLP")
    assert uri.startswith("otpauth://totp/")
    assert "secret=ABC" in uri and "issuer=Ramclouds%20LLP" in uri


if __name__ == "__main__":
    passed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            passed += 1
    print(f"{passed} authenticator tests passed")
