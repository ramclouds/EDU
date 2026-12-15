"""Bring every school's database up to date with the current code.

Run this after each release that changes the database (a new table or column),
and once after Phase 4. It creates missing tables, adds missing columns, and
re-seeds the default roles and permissions. It never drops or changes data.

    python scripts/update_school_databases.py --dry-run
    python scripts/update_school_databases.py
    python scripts/update_school_databases.py --school apec

Changes it cannot make on its own (a NOT NULL column without a default, an index,
a renamed column) are listed under "needs a hand-written migration".
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"))

from app import create_app  # noqa: E402

from utils.platform import School  # noqa: E402
from utils.tenant_routing import ensure_tenant_schema, tenant_engine, tenant_scope  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--school", help="update only this tenant ID")
    parser.add_argument("--dry-run", action="store_true", help="show what would change, change nothing")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        query = School.query.filter(School.database_name.isnot(None)).order_by(School.id)
        if args.school:
            query = query.filter_by(tenant_id=args.school)
        targets = [(s.tenant_id or s.school_code, s.database_name) for s in query.all()]
        if not targets:
            print("No matching schools.")
            return 1

        failed, manual = [], []
        for name, database in targets:
            try:
                result = ensure_tenant_schema(tenant_engine(database), dry_run=args.dry_run)
                if not args.dry_run:
                    with tenant_scope(database):
                        from utils.rolePermissionManagement import seed_rbac_defaults
                        seed_rbac_defaults()
            except Exception as exc:  # keep going: one broken school must not block the rest
                print(f"{name}: FAILED ({exc.__class__.__name__}: {exc})")
                failed.append(name)
                continue
            changes = len(result["created_tables"]) + len(result["added_columns"])
            verb = "would change" if args.dry_run else "updated"
            print(f"{name}: {verb} {changes} item(s)" if changes else f"{name}: up to date")
            for t in result["created_tables"]:
                print(f"    + table {t}")
            for c in result["added_columns"]:
                print(f"    + column {c}")
            for item in result["skipped"]:
                manual.append(f"{name}: {item}")

        if manual:
            print("\nNeeds a hand-written migration:")
            for line in manual:
                print("  - " + line)
        if failed:
            print("\nFAILED: " + ", ".join(failed))
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main())
