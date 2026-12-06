"""Authenticator app (two-step sign-in) for every signed-in user.

Setup: POST shows the secret once (the QR code is built from the link in `uri`). PUT confirms
it with a code from the app, which turns it on. DELETE turns it off, after the password and a
current code. Sign-in then asks for a code (see Login in utils/auth.py).
"""
from flask import g, jsonify, request
from flask.views import MethodView

from utils import secret_box
from utils.auth import bcrypt, db
from utils.auth_middleware import login_required
from utils.totp import new_secret, open_secret, provisioning_uri, seal_secret, verify


def _account_label(user):
    return str(getattr(user, "email", None) or getattr(user, "username", None) or "user")


def _issuer():
    try:
        from utils.tenant_routing import platform_school_snapshot
        school = platform_school_snapshot(getattr(g, "tenant_school_id", None))
        if school and school.name:
            return school.name[:60]
    except Exception:  # the label is cosmetic: never fail setup over it
        pass
    return "EDU System"


def _key_error():
    return jsonify({
        "error": "Two-step sign-in is not set up on this server yet. An administrator must add TWO_FACTOR_ENCRYPTION_KEY to the server settings.",
        "error_code": "ENCRYPTION_KEY_MISSING",
    }), 503


class UserTwoFactorAPI(MethodView):
    decorators = [login_required]

    def get(self):
        user = request.user
        return jsonify({
            "enabled": bool(user.totp_enabled),
            "setup_started": bool(user.totp_secret and not user.totp_enabled),
        }), 200

    def post(self):
        """Start (or restart) setup. Returns the secret and the setup link."""
        user = request.user
        if user.totp_enabled:
            return jsonify({"error": "Two-step sign-in is already on. Turn it off first to set it up again."}), 409
        secret = new_secret()
        try:
            user.totp_secret = seal_secret(secret)
        except secret_box.SecretKeyMissing:
            return _key_error()
        user.totp_last_counter = None
        db.session.commit()
        return jsonify({
            "secret": secret,
            "uri": provisioning_uri(secret, _account_label(user), issuer=_issuer()),
        }), 200

    def put(self):
        """Confirm setup with a code from the app. Turns two-step sign-in on."""
        user = request.user
        data = request.get_json(silent=True) or {}
        if user.totp_enabled:
            return jsonify({"error": "Two-step sign-in is already on."}), 409
        if not user.totp_secret:
            return jsonify({"error": "Start the setup first."}), 400
        try:
            secret = open_secret(user.totp_secret)
        except secret_box.SecretKeyMissing:
            return _key_error()
        step = verify(secret, data.get("code"))
        if step is None:
            return jsonify({"error": "That code is not right. Enter the newest code from your app."}), 400
        user.totp_enabled = True
        user.totp_last_counter = step
        db.session.commit()
        return jsonify({"message": "Two-step sign-in is on.", "enabled": True}), 200

    def delete(self):
        """Turn two-step sign-in off. Needs the password and a current code."""
        user = request.user
        data = request.get_json(silent=True) or {}
        if not user.totp_enabled:
            return jsonify({"error": "Two-step sign-in is not on."}), 400
        if not bcrypt.check_password_hash(user.password, str(data.get("password") or "")):
            return jsonify({"error": "Password is not right."}), 401
        try:
            secret = open_secret(user.totp_secret)
        except secret_box.SecretKeyMissing:
            return _key_error()
        step = verify(secret, data.get("code"), last_counter=user.totp_last_counter)
        if step is None:
            return jsonify({"error": "That code is not right. Enter the newest code from your app."}), 400
        user.totp_enabled = False
        user.totp_secret = None
        user.totp_last_counter = None
        db.session.commit()
        return jsonify({"message": "Two-step sign-in is off.", "enabled": False}), 200
