"""Remove duplicate examination notices and notifications created before the fix.

Before the fix, one exam could create several identical notices (one per subject) and
several identical notifications (one per save). For each school this keeps the oldest copy
of each duplicate and deletes the rest.

    python scripts/cleanup_exam_duplicates.py            # report only (dry run)
    python scripts/cleanup_exam_duplicates.py --apply    # delete the duplicates

Run with the app stopped, after a database backup.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"), encoding="utf-8-sig")

from app import create_app  # noqa: E402

from utils.announcement import Notice  # noqa: E402
from utils.auth import db  # noqa: E402
from utils.Notifications import Notification  # noqa: E402
from utils.platform import School  # noqa: E402
from utils.tenant_routing import tenant_scope  # noqa: E402


def _duplicates(rows, key):
    """Rows that repeat an earlier row's key (the earliest row of each key is kept)."""
    seen, extra = set(), []
    for row in sorted(rows, key=lambda r: r.id):
        k = key(row)
        if k in seen:
            extra.append(row)
        else:
            seen.add(k)
    return extra


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="delete the duplicates (default: report only)")
    args = parser.parse_args()

    app = create_app()
    total_notices = total_notifs = 0
    with app.app_context():
        for school in School.query.filter(School.database_name.isnot(None)).all():
            with tenant_scope(school.database_name):
                notices = Notice.query.filter_by(category="Examination").all()
                notice_dupes = _duplicates(notices, lambda n: (n.title, n.academic_class_id))
                notifs = Notification.query.filter_by(type="exam").all()
                notif_dupes = _duplicates(notifs, lambda n: (n.student_id, n.title))

                if notice_dupes or notif_dupes:
                    print(f"{school.tenant_id}: {len(notice_dupes)} notice(s), {len(notif_dupes)} notification(s) duplicated")
                for row in notice_dupes:
                    if args.apply:
                        db.session.delete(row)
                for row in notif_dupes:
                    if args.apply:
                        db.session.delete(row)
                if args.apply:
                    db.session.commit()
                total_notices += len(notice_dupes)
                total_notifs += len(notif_dupes)

    action = "deleted" if args.apply else "would delete (dry run; add --apply)"
    print(f"Total {action}: {total_notices} notice(s), {total_notifs} notification(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
