"""Encrypts secrets that must be stored (SMTP passwords) and decrypts them when used.

Uses Fernet (AES-128-CBC + HMAC) from the `cryptography` package. The key comes from the
SMTP_ENCRYPTION_KEY setting, never from the database. Generate one with:
    python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
Keep that key safe. If it is lost, stored SMTP passwords cannot be read and must be re-entered.
"""
import os


class SecretKeyMissing(Exception):
    """No usable encryption key is configured, or the stored value cannot be opened with it."""


# Each kind of secret has its own key, so one leaked key does not expose everything.
SMTP_KEY_ENV = "SMTP_ENCRYPTION_KEY"
DB_CREDENTIAL_KEY_ENV = "DB_CREDENTIAL_ENCRYPTION_KEY"
TWO_FACTOR_KEY_ENV = "TWO_FACTOR_ENCRYPTION_KEY"


_dev_key_warned = False


def _development_two_factor_key():
    """Development only: derive the authenticator key from the app secret, so two-step sign-in
    works on a development machine that has no key yet. Production never does this."""
    global _dev_key_warned
    import base64
    import hashlib

    app_secret = (os.getenv("APP_SECRET_KEY") or os.getenv("JWT_SECRET") or "").strip()
    if not _dev_key_warned:
        _dev_key_warned = True
        import logging
        logging.getLogger(__name__).warning(
            "TWO_FACTOR_ENCRYPTION_KEY is not set. Using a development key derived from the app secret. "
            "Set TWO_FACTOR_ENCRYPTION_KEY before going live (python scripts/generate_keys.py)."
        )
    digest = hashlib.sha256(b"edu-two-factor:" + (app_secret or "dev-only-insecure-secret").encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii")


def _fernet(key_env):
    key = (os.getenv(key_env) or "").strip()
    if not key and key_env == TWO_FACTOR_KEY_ENV and os.getenv("FLASK_ENV", "development") == "development":
        key = _development_two_factor_key()
    if not key:
        raise SecretKeyMissing(
            f"{key_env} is not set on the server, so two-step sign-in cannot be used yet. "
            "An administrator must add it to the server settings (see scripts/generate_keys.py)."
        )
    try:
        from cryptography.fernet import Fernet
    except ImportError as exc:
        raise SecretKeyMissing("The 'cryptography' package is not installed on the server.") from exc
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise SecretKeyMissing(f"{key_env} is not a valid Fernet key.") from exc


def encrypt(text, key_env=SMTP_KEY_ENV):
    return _fernet(key_env).encrypt(text.encode("utf-8")).decode("ascii")


def decrypt(token, key_env=SMTP_KEY_ENV):
    from cryptography.fernet import InvalidToken
    try:
        return _fernet(key_env).decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretKeyMissing(
            f"The stored secret cannot be read with the current {key_env}. Re-enter it."
        ) from exc
