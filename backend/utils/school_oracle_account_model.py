"""Platform table: one Oracle account per school. The password is stored encrypted only."""
from datetime import datetime

from utils.auth import db


class SchoolOracleAccount(db.Model):
    __tablename__ = "school_oracle_accounts"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id", ondelete="CASCADE"),
                          nullable=False, unique=True)
    database_name = db.Column(db.String(64), nullable=False, unique=True)
    oracle_username = db.Column(db.String(128), nullable=False, unique=True)
    password_encrypted = db.Column(db.String(1024), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    password_rotated_at = db.Column(db.DateTime, nullable=True)
    last_revealed_at = db.Column(db.DateTime, nullable=True)
