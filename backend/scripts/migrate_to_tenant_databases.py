"""Move each school's rows from the shared database into the school's own database.

Run with the app STOPPED, so nothing is written to the shared database during the copy.

    python scripts/migrate_to_tenant_databases.py --dry-run
    python scripts/migrate_to_tenant_databases.py                     # all schools
    python scripts/migrate_to_tenant_databases.py --school apec       # one school
    python scripts/migrate_to_tenant_databases.py --legacy-school apec
        Rows with school_id NULL (created before multi-tenancy) are given to
        this school. Use it for the single school that owned the old install.
    python scripts/migrate_to_tenant_databases.py --rebuild --school apec
        Drops and recreates that school's database first (use only if a
        previous run failed partway).

What is copied, per school:
  * tables with school_id   -> rows where school_id = this school
                               (rbac_roles also takes the shared NULL default roles)
  * tables without school_id -> rows whose foreign keys point at rows already
                               copied (children of the rows above)
  * lookup tables with no school_id and no foreign keys -> all rows

The source rows are NOT deleted. Verify, then delete the moved rows from the
shared database in a separate step, once you are happy.
"""

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import sqlalchemy as sa  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"))

from app import create_app  # noqa: E402

from utils.auth import db  # noqa: E402
from utils.platform import School, tenant_database_name  # noqa: E402
from utils.tenant_routing import (  # noqa: E402
    PLATFORM_ONLY_TABLES,
    create_school_database_schema,
    drop_school_database,
)

# Tables where school_id NULL means "shared default", copied into every school.
SHARED_NULL_ROW_TABLES = {"rbac_roles"}
CHUNK = 500


def school_snapshot(school):
    return {c.name: getattr(school, c.name) for c in School.__table__.columns}


def tenant_tables():
    return [
        t for t in db.metadata.sorted_tables
        if t.name not in PLATFORM_ONLY_TABLES and t.name != "schools"
    ]


def select_source_rows(src, inspector, table, school_pk, legacy):
    """Rows for one table from the shared DB, as dicts of the columns both sides have."""
    src_cols = {c["name"] for c in inspector.get_columns(table.name)}
    common = [c for c in table.columns if c.name in src_cols]
    if not common:
        return []

    if "school_id" in src_cols and "school_id" in table.c:
        conds = [table.c.school_id == school_pk]
        if table.name in SHARED_NULL_ROW_TABLES or legacy:
            conds.append(table.c.school_id.is_(None))
        with src.connect() as conn:
            rows = conn.execute(sa.select(*common).where(sa.or_(*conds))).mappings().all()
        out = []
        for row in rows:
            row = dict(row)
            if row.get("school_id") is None and table.name not in SHARED_NULL_ROW_TABLES:
                row["school_id"] = school_pk
            out.append(row)
        return out

    with src.connect() as conn:
        rows = conn.execute(sa.select(*common)).mappings().all()
    return [dict(r) for r in rows]


def filter_by_foreign_keys(rows, table, target_keys):
    """Keep rows whose foreign-key values already exist in the target database."""
    if not table.foreign_keys:
        return rows
    kept = []
    for row in rows:
        ok = True
        for fk in table.foreign_keys:
            value = row.get(fk.parent.name)
            if value is None:
                continue
            ref = (fk.column.table.name, fk.column.name)
            if value not in target_keys.get(ref, set()):
                ok = False
                break
        if ok:
            kept.append(row)
    return kept


def count_source(src, inspector, table, school_pk, legacy):
    return len(select_source_rows(src, inspector, table, school_pk, legacy))


def migrate_school(school, legacy, dry_run, rebuild):
    src = db.engine
    inspector = sa.inspect(src)
    school_pk = school.id
    name = school.database_name or tenant_database_name(school.school_code)
    print(f"\n== {school.tenant_id} (school id {school_pk}) -> database {name}")

    if dry_run:
        totals = {}
        for table in tenant_tables():
            if table.name not in inspector.get_table_names():
                continue
            n = count_source(src, inspector, table, school_pk, legacy)
            if n:
                totals[table.name] = n
        for t, n in totals.items():
            print(f"   {t}: {n} rows")
        print(f"   (dry run: {sum(totals.values())} rows would be copied)")
        return True

    if rebuild:
        drop_school_database(name)
    snapshot = school_snapshot(school)
    snapshot["database_name"] = name
    target = create_school_database_schema(snapshot)

    if target.dialect.name == "mysql":
        pre = "SET FOREIGN_KEY_CHECKS=0"
        post = "SET FOREIGN_KEY_CHECKS=1"
    else:
        pre = post = None

    expected = {}
    target_keys = {}  # (table, column) -> set of values present in target
    with target.begin() as tgt:
        if pre:
            tgt.execute(sa.text(pre))

        # the school's own row was copied by create_school_database_schema
        target_keys[("schools", "id")] = {r[0] for r in tgt.execute(sa.text("SELECT id FROM schools")).all()}
        for table in tenant_tables():
            if table.name not in inspector.get_table_names():
                print(f"   {table.name}: not in shared DB, skipped")
                continue

            rows = select_source_rows(src, inspector, table, school_pk, legacy)
            has_school = any(c.name == "school_id" for c in table.columns)
            if not has_school:
                rows = filter_by_foreign_keys(rows, table, target_keys)

            expected[table.name] = len(rows)
            if rows:
                for i in range(0, len(rows), CHUNK):
                    tgt.execute(table.insert(), rows[i:i + CHUNK])

            # remember which keys now exist so child tables can be checked
            pk_cols = [c for c in table.primary_key.columns]
            for col in pk_cols:
                target_keys[(table.name, col.name)] = {
                    r[0] for r in tgt.execute(sa.select(col)).all()
                }
            if rows:
                print(f"   {table.name}: {len(rows)} rows")

        if post:
            tgt.execute(sa.text(post))

    # verify
    problems = []
    with target.connect() as tgt:
        for table_name, want in expected.items():
            got = tgt.execute(sa.text(f"SELECT COUNT(*) FROM {table_name}")).scalar()
            if got != want:
                problems.append(f"{table_name}: copied {got}, expected {want}")
    if problems:
        print("   VERIFY FAILED:\n     " + "\n     ".join(problems))
        return False
    print(f"   verified: {sum(expected.values())} rows across {len(expected)} tables")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--school", help="migrate only this tenant_id")
    parser.add_argument("--legacy-school", help="tenant_id that owns rows with school_id NULL")
    parser.add_argument("--dry-run", action="store_true", help="count rows, write nothing")
    parser.add_argument("--rebuild", action="store_true", help="drop and recreate the school database first")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        query = School.query.filter_by(is_archived=False).order_by(School.id)
        if args.school:
            query = query.filter_by(tenant_id=args.school)
        schools = query.all()
        if not schools:
            print("No matching schools. Set School.tenant_id first (see the Phase 3 migration).")
            return 1

        failed = []
        for school in schools:
            if not school.tenant_id:
                print(f"\n== school {school.school_code} has no tenant_id; set one, then rerun.")
                failed.append(school.school_code)
                continue
            legacy = bool(args.legacy_school and args.legacy_school == school.tenant_id)
            snapshot = school_snapshot(school)  # read while attached
            if not migrate_school(_Detached(snapshot), legacy, args.dry_run, args.rebuild):
                failed.append(school.tenant_id)

        if failed:
            print("\nFAILED: " + ", ".join(map(str, failed)))
            return 1
        print("\nAll schools migrated." if not args.dry_run else "\nDry run complete.")
        return 0


class _Detached:
    """Attribute view over a School snapshot, usable after the session is gone."""

    def __init__(self, data):
        self.__dict__.update(data)


if __name__ == "__main__":
    sys.exit(main())
