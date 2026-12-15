"""Move assignment files from the old shared folders into each school's own folder.

Before this update, files were saved in folders shared by every school, and their links
point at the old location. Each file is found by name in the old folders, copied into
  Assignment_Files/<school id>/   (teacher attachments)
  Submitted_Assignments/<school id>/   (student submissions)
and the originals are left where they are. Run with the app stopped.

    python scripts/migrate_assignment_files.py --dry-run   # show what would move
    python scripts/migrate_assignment_files.py             # move, then list anything missing
"""
import argparse
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"), encoding="utf-8-sig")

from app import create_app  # noqa: E402

from utils.assignments import (  # noqa: E402
    ASSIGNMENT_BASE,
    UPLOAD_BASE,
    AssignmentFile,
    AssignmentSubmission,
)
from utils.platform import School  # noqa: E402
from utils.tenant_routing import tenant_scope  # noqa: E402

# Where the old code may have left files (the server was started from different folders).
LEGACY_TEACHER = [
    os.path.join(ROOT, "Assignment_Files"),
    os.path.join(ROOT, "..", "Assignment_Files"),
    os.path.join(os.getcwd(), "Assignment_Files"),
]
LEGACY_SUBMITTED = [
    os.path.join(ROOT, "Submitted_Assignments"),
    os.path.join(ROOT, "..", "Submitted_Assignments"),
    os.path.join(os.getcwd(), "Submitted_Assignments"),
]


def _find(candidates, relative):
    for base in candidates:
        path = os.path.abspath(os.path.join(base, relative))
        if path.startswith(os.path.abspath(base) + os.sep) and os.path.isfile(path):
            return path
    return None


def _move(source, dest_root, school_id, relative, dry_run):
    dest = os.path.join(dest_root, str(school_id), relative)
    if os.path.exists(dest):
        return "already there"
    if dry_run:
        return "would copy"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copy2(source, dest)
    return "copied"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    app = create_app()
    counts = {"copied": 0, "would copy": 0, "already there": 0}
    missing = []
    with app.app_context():
        for school in School.query.filter(School.database_name.isnot(None)).all():
            with tenant_scope(school.database_name):
                for row in AssignmentFile.query.all():
                    url = row.file_url or ""
                    if not url.startswith("/Assignment_Files/"):
                        continue
                    relative = os.path.basename(url)
                    source = _find(LEGACY_TEACHER, relative)
                    if not source:
                        missing.append(f"{school.tenant_id}: attachment {relative}")
                        continue
                    status = _move(source, ASSIGNMENT_BASE, school.id, relative, args.dry_run)
                    counts[status] += 1

                for row in AssignmentSubmission.query.all():
                    url = row.submission_file_url or ""
                    if not url.startswith("/Submitted_Assignments/"):
                        continue
                    relative = os.path.normpath(url[len("/Submitted_Assignments/"):])
                    if relative.startswith(".."):
                        missing.append(f"{school.tenant_id}: unsafe path {url}")
                        continue
                    source = _find(LEGACY_SUBMITTED, relative)
                    if not source:
                        missing.append(f"{school.tenant_id}: submission {relative}")
                        continue
                    status = _move(source, UPLOAD_BASE, school.id, relative, args.dry_run)
                    counts[status] += 1

    print(f"copied: {counts['copied']}  would copy: {counts['would copy']}  already there: {counts['already there']}")
    if missing:
        print("\nNot found in any old folder (these will still show 'File not found'):")
        for line in missing:
            print("  -", line)
        return 1
    print("All assignment files are in their school folders.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
