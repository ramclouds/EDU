"""
Full data export of one school, taken before the school is permanently deleted.

The export is a zip file containing:
  manifest.json       the school, when it was exported, and row counts per table
  tables/<name>.json  every row of every table in the school's database

Secret columns (passwords, session tokens, TOTP secrets) are never exported.
Each export is recorded against the school. A school can only be deleted with an export
made in the last EXPORT_VALID_MINUTES minutes.
"""

import base64
import io
import json
import logging
import uuid
import zipfile
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from flask import Response, jsonify, request
from flask.views import MethodView
from sqlalchemy import select

from utils.auth import db
from utils.database import PLATFORM_TABLE_NAMES, schema_snapshot
from utils.platform import School, audit, developer_required
from utils.tenant_routing import tenant_engine

logger = logging.getLogger(__name__)

EXPORT_VALID_MINUTES = 60
SECRET_COLUMNS = {
    "password", "auth_token", "token_expires_at",
    "totp_secret", "totp_last_counter", "session_started_at",
}


class SchoolExport(db.Model):
    """One row per backup. Used to check that a backup exists before a school is deleted."""

    __tablename__ = "school_exports"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id", ondelete="CASCADE"), nullable=False)
    export_id = db.Column(db.String(64), nullable=False, unique=True)
    table_count = db.Column(db.Integer, nullable=True)
    row_count = db.Column(db.Integer, nullable=True)
    size_bytes = db.Column(db.Integer, nullable=True)
    created_by = db.Column(db.String(100), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


def _jsonable(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (bytes, bytearray)):
        return base64.b64encode(bytes(value)).decode("ascii")
    return str(value)


def build_school_export(database_name, school_info):
    """Returns (zip_bytes, table_count, row_count) for one school database."""
    tables = [t for t in db.metadata.sorted_tables if t.name not in PLATFORM_TABLE_NAMES]
    manifest_tables = []
    total_rows = 0
    buffer = io.BytesIO()
    engine = tenant_engine(database_name)
    with engine.connect() as connection:
        existing_tables, _ = schema_snapshot(connection)
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for table in tables:
                if table.name.lower() not in existing_tables:
                    manifest_tables.append({"table": table.name, "rows": 0, "status": "not present"})
                    continue
                columns = [c for c in table.columns if c.name not in SECRET_COLUMNS]
                rows = connection.execute(select(*columns)).mappings().all()
                records = [{k: _jsonable(v) for k, v in row.items()} for row in rows]
                archive.writestr(
                    f"tables/{table.name}.json",
                    json.dumps(records, ensure_ascii=False, indent=2),
                )
                total_rows += len(records)
                manifest_tables.append({
                    "table": table.name,
                    "rows": len(records),
                    "columns": [c.name for c in columns],
                    "status": "exported",
                })
            manifest = {
                "school": school_info,
                "exported_at": datetime.utcnow().isoformat() + "Z",
                "excluded_columns": sorted(SECRET_COLUMNS),
                "table_count": len(manifest_tables),
                "row_count": total_rows,
                "tables": manifest_tables,
            }
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return buffer.getvalue(), len(manifest_tables), total_rows


def verify_export(school_pk, export_id):
    """True only if this school has a backup with this ID, made within the allowed window."""
    if not export_id:
        return False
    record = SchoolExport.query.filter_by(school_id=school_pk, export_id=export_id).first()
    if record is None:
        return False
    return datetime.utcnow() - record.created_at <= timedelta(minutes=EXPORT_VALID_MINUTES)


class SchoolExportAPI(MethodView):
    @developer_required
    def get(self, school_id):
        school = db.session.get(School, school_id)
        if school is None:
            return jsonify({"error": "School not found.", "error_code": "NOT_FOUND"}), 404
        if not school.database_name:
            return jsonify({"error": "This school has no database to export."}), 409

        school_pk, name, code, database_name = school.id, school.name, school.school_code, school.database_name
        school_info = {"id": school_pk, "name": name, "school_code": code, "tenant_id": school.tenant_id}
        payload, table_count, row_count = build_school_export(database_name, school_info)

        export_id = uuid.uuid4().hex
        db.session.add(SchoolExport(
            school_id=school_pk,
            export_id=export_id,
            table_count=table_count,
            row_count=row_count,
            size_bytes=len(payload),
            created_by=request.developer_username,
        ))
        db.session.commit()
        audit("school.exported", school=school, detail=f"{code}: {row_count} rows in {table_count} tables")

        filename = f"{code}-backup-{datetime.utcnow():%Y%m%d-%H%M%S}.zip"
        response = Response(payload, mimetype="application/zip")
        response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
        response.headers["X-Export-Id"] = export_id
        response.headers["Access-Control-Expose-Headers"] = "Content-Disposition, X-Export-Id"
        return response



def register_school_export_routes(app):
    app.add_url_rule(
        "/api/developer/schools/<int:school_id>/export",
        view_func=SchoolExportAPI.as_view("school_export"),
        methods=["GET"],
    )
