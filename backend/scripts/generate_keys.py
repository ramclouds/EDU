"""Print the server keys the app needs. Copy them into backend/.env once per environment.

    python scripts/generate_keys.py

Keep these values safe. If DB_CREDENTIAL_ENCRYPTION_KEY or TWO_FACTOR_ENCRYPTION_KEY is lost,
the secrets encrypted with it must be entered again.
"""
from cryptography.fernet import Fernet
import secrets

print("# Paste into backend/.env")
print(f"APP_SECRET_KEY={secrets.token_urlsafe(48)}")
print(f"DB_CREDENTIAL_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
print(f"TWO_FACTOR_ENCRYPTION_KEY={Fernet.generate_key().decode()}")
