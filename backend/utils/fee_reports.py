"""Fee reports for the Accounts dashboard.

One filter set drives every number and every download, so the cards, the statement, the pending
list and the CSV files always agree:
  scope        school | class | section | student
  division_id  class (required for class and section scopes)
  section_id   section (required for the section scope)
  student_id   student (required for the student scope)
  batch_id     academic year batch
  academic_year  text year, matched to fee records
  date_from, date_to   payment dates for statements (due dates for pending fees)
  payment_mode, collected_by (admin id)

Money uses the same rules as the rest of accounts (see fee_totals in utils/accounts.py).
"""
import csv
import io
import logging
from datetime import date, datetime, timedelta

from flask import jsonify, request
from flask.views import MethodView

from utils.accounts import (
    FeeInstallment,
    FeePayment,
    _student_class_details,
    _students_for_scope,
    authorize_accounts_admin,
    current_school_id,
    fee_totals,
)
from utils.auth import Admin, Student, db
from utils.auth_middleware import login_required
from utils.mail_admin import send_school_notification
from utils.smtp_sender import EMAIL_RE
from utils.Notifications import create_notification

logger = logging.getLogger(__name__)

SCOPES = ("school", "class", "section", "student")
OPEN_STATUSES = ("Pending", "Partial", "Overdue")
MAX_RECIPIENTS = 20
DRILL_METRICS = {
    "collected_today": "Collected today",
    "collected_month": "Collected this month",
    "collected_year": "Collected this year",
    "payments_today": "Payments today",
    "pending_all": "Pending fees",
    "overdue": "Overdue fees",
    "students_pending": "Students with pending fees",
}

STATEMENT_COLUMNS = [
    ("paid_at", "Date and time"), ("receipt", "Receipt"), ("student_code", "Student ID"),
    ("student_name", "Student"), ("class_name", "Class"), ("fee", "Fee"), ("amount", "Amount"),
    ("payment_mode", "Payment mode"), ("reference", "Reference"), ("collected_by", "Collected by"),
]
PENDING_COLUMNS = [
    ("student_code", "Student ID"), ("student_name", "Student"), ("class_name", "Class"),
    ("fee", "Fee"), ("sequence", "Installment"), ("due_date", "Due date"), ("status", "Status"),
    ("amount", "Fee amount"), ("paid", "Paid"), ("balance", "Balance"),
]
STUDENT_COLUMNS = [
    ("student_code", "Student ID"), ("student_name", "Student"), ("class_name", "Class"),
    ("pending_count", "Open fees"), ("balance", "Total pending"),
]


# ------------------------------------------------------------------ filters
def _int(value):
    try:
        return int(value) if value not in (None, "", "null") else None
    except (TypeError, ValueError):
        return None


def _date(value):
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return None


class FilterError(ValueError):
    pass


def parse_filters(args):
    f = {
        "scope": (args.get("scope") or "school").strip().lower(),
        "division_id": _int(args.get("division_id")),
        "section_id": _int(args.get("section_id")),
        "student_id": _int(args.get("student_id")),
        "batch_id": _int(args.get("batch_id")),
        "academic_year": (args.get("academic_year") or "").strip() or None,
        "date_from": _date(args.get("date_from")),
        "date_to": _date(args.get("date_to")),
        "payment_mode": (args.get("payment_mode") or "").strip() or None,
        "collected_by": _int(args.get("collected_by")),
    }
    if f["scope"] not in SCOPES:
        raise FilterError("Scope must be school, class, section or student")
    if f["scope"] in ("class", "section") and not f["division_id"]:
        raise FilterError("Choose a class for this report")
    if f["scope"] == "section" and not f["section_id"]:
        raise FilterError("Choose a section for this report")
    if f["scope"] == "student" and not f["student_id"]:
        raise FilterError("Choose a student for this report")
    if f["date_from"] and f["date_to"] and f["date_from"] > f["date_to"]:
        raise FilterError("The start date is after the end date")
    return f


def describe_filters(f):
    parts = []
    if f["scope"] == "class":
        parts.append("class")
    elif f["scope"] == "section":
        parts.append("class and section")
    elif f["scope"] == "student":
        parts.append("one student")
    else:
        parts.append("whole school")
    if f["academic_year"]:
        parts.append(f"year {f['academic_year']}")
    if f["date_from"] or f["date_to"]:
        parts.append(f"{f['date_from'] or 'start'} to {f['date_to'] or 'today'}")
    if f["payment_mode"]:
        parts.append(f"mode {f['payment_mode']}")
    return ", ".join(parts)


def _scope_student_ids(f):
    """None means the whole school. A set means only those students."""
    if f["scope"] == "school":
        return None
    if f["scope"] == "student":
        return {f["student_id"]}
    rows = _students_for_scope(
        batch_id=f["batch_id"],
        division_id=f["division_id"] if f["scope"] in ("class", "section") else None,
        section_id=f["section_id"] if f["scope"] == "section" else None,
    )
    return {s.id for s in rows}


# ------------------------------------------------------------------ data
def _payments(f, date_from=None, date_to=None):
    query = FeePayment.query.filter(
        FeePayment.school_id == current_school_id(), FeePayment.status == "Success"
    )
    ids = _scope_student_ids(f)
    if ids is not None:
        query = query.filter(FeePayment.student_id.in_(list(ids)))
    start = date_from or f["date_from"]
    end = date_to or f["date_to"]
    if start:
        query = query.filter(FeePayment.payment_date >= start)
    if end:
        query = query.filter(FeePayment.payment_date <= end)
    if f["payment_mode"]:
        query = query.filter(FeePayment.payment_mode == f["payment_mode"])
    if f["collected_by"]:
        query = query.filter(FeePayment.received_by == f["collected_by"])
    if f["academic_year"]:
        query = query.join(FeeInstallment, FeeInstallment.id == FeePayment.installment_id).filter(
            FeeInstallment.academic_year == f["academic_year"]
        )
    return query.order_by(FeePayment.paid_at.desc(), FeePayment.id.desc()).all()


def _pending(f):
    query = FeeInstallment.query.filter(
        FeeInstallment.school_id == current_school_id(), FeeInstallment.status.in_(list(OPEN_STATUSES))
    )
    ids = _scope_student_ids(f)
    if ids is not None:
        query = query.filter(FeeInstallment.student_id.in_(list(ids)))
    if f["academic_year"]:
        query = query.filter(FeeInstallment.academic_year == f["academic_year"])
    if f["date_from"]:
        query = query.filter(FeeInstallment.due_date >= f["date_from"])
    if f["date_to"]:
        query = query.filter(FeeInstallment.due_date <= f["date_to"])
    return [i for i in query.order_by(FeeInstallment.due_date, FeeInstallment.id).all() if i.balance() > 0]


class _Lookup:
    """Caches student, class, installment and collector names for a report."""

    def __init__(self):
        self.students, self.classes, self.admins, self.installments = {}, {}, {}, {}

    def student(self, sid):
        if sid not in self.students:
            self.students[sid] = db.session.get(Student, sid) if sid else None
        return self.students[sid]

    def class_name(self, sid):
        if sid not in self.classes:
            details = _student_class_details(sid) if sid else {}
            self.classes[sid] = details.get("class_name") or ""
        return self.classes[sid]

    def admin_name(self, aid):
        if not aid:
            return ""
        if aid not in self.admins:
            a = db.session.get(Admin, aid)
            self.admins[aid] = f"{a.first_name} {a.last_name}".strip() if a else f"admin #{aid}"
        return self.admins[aid]

    def installment(self, iid):
        if iid and iid not in self.installments:
            self.installments[iid] = db.session.get(FeeInstallment, iid)
        return self.installments.get(iid)


def _student_name(lk, sid):
    s = lk.student(sid)
    return (f"{s.first_name} {s.last_name}".strip(), s.student_id) if s else ("", "")


def statement_rows(f, date_from=None, date_to=None):
    lk = _Lookup()
    rows = []
    for p in _payments(f, date_from, date_to):
        name, code = _student_name(lk, p.student_id)
        inst = lk.installment(p.installment_id)
        # Older payments have no recorded time: show the date only, never a made-up midnight.
        rows.append({
            "paid_at": p.paid_at.strftime("%d-%m-%Y %H:%M:%S") if p.paid_at else p.payment_date.strftime("%d-%m-%Y"),
            "paid_at_iso": p.paid_at.isoformat() if p.paid_at else None,
            "payment_date": p.payment_date.isoformat(),
            "receipt": p.receipt_number,
            "student_code": code,
            "student_name": name,
            "class_name": lk.class_name(p.student_id),
            "fee": inst.title if inst else "Fee payment",
            "amount": round(float(p.amount or 0), 2),
            "payment_mode": p.payment_mode,
            "reference": p.transaction_ref or "",
            "collected_by": lk.admin_name(p.received_by),
        })
    return rows


def pending_rows(f):
    lk = _Lookup()
    rows = []
    for i in _pending(f):
        name, code = _student_name(lk, i.student_id)
        rows.append({
            "student_code": code,
            "student_name": name,
            "class_name": lk.class_name(i.student_id),
            "fee": i.title,
            "sequence": i.sequence_no or "",
            "due_date": i.due_date.isoformat() if i.due_date else "",
            "status": i.status,
            "amount": round(float(i.net_payable()), 2),
            "paid": round(float(i.paid_amount or 0), 2),
            "balance": round(i.balance(), 2),
            "student_id": i.student_id,
        })
    return rows


def students_pending_rows(f):
    """One row per student who still owes money, with the total."""
    grouped = {}
    for row in pending_rows(f):
        key = row["student_id"]
        g = grouped.setdefault(key, {
            "student_code": row["student_code"], "student_name": row["student_name"],
            "class_name": row["class_name"], "pending_count": 0, "balance": 0.0, "student_id": key,
        })
        g["pending_count"] += 1
        g["balance"] = round(g["balance"] + row["balance"], 2)
    return sorted(grouped.values(), key=lambda r: -r["balance"])


def _sum(rows, key="amount"):
    return round(sum(float(r[key]) for r in rows), 2)


def summary(f):
    today = date.today()
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)

    today_rows = statement_rows(f, today, today)
    month_rows = statement_rows(f, month_start, today)
    year_rows = statement_rows(f, year_start, today)
    range_rows = statement_rows(f)
    pending = pending_rows(f)
    students_pending = {r["student_id"] for r in pending}

    by_mode, by_collector = {}, {}
    for r in range_rows:
        by_mode[r["payment_mode"]] = round(by_mode.get(r["payment_mode"], 0) + r["amount"], 2)
        by_collector[r["collected_by"] or "—"] = round(by_collector.get(r["collected_by"] or "—", 0) + r["amount"], 2)

    cards = {
        "collected_today": {"label": "Collected today", "value": _sum(today_rows), "count": len(today_rows)},
        "collected_month": {"label": "Collected this month", "value": _sum(month_rows), "count": len(month_rows)},
        "collected_year": {"label": "Collected this year", "value": _sum(year_rows), "count": len(year_rows)},
        "collected_range": {"label": "Collected in period", "value": _sum(range_rows), "count": len(range_rows)},
        "pending_all": {"label": "Pending fees", "value": round(sum(r["balance"] for r in pending), 2), "count": len(pending)},
        "overdue": {
            "label": "Overdue fees",
            "value": round(sum(r["balance"] for r in pending if r["status"] == "Overdue"), 2),
            "count": sum(1 for r in pending if r["status"] == "Overdue"),
        },
        "students_pending": {"label": "Students with pending fees", "value": len(students_pending), "count": len(students_pending)},
        "payments_today": {"label": "Payments today", "value": len(today_rows), "count": len(today_rows)},
    }
    return {
        "filters": f,
        "description": describe_filters(f),
        "cards": cards,
        "by_mode": by_mode,
        "by_collector": by_collector,
        "trends": trends(f),
        "school_pending_total": fee_totals()["outstanding"],
    }


def trends(f):
    """Daily (last 31 days), monthly (last 12 months) and yearly collections."""
    today = date.today()
    all_rows = statement_rows(f)
    daily = {}
    monthly = {}
    yearly = {}
    for r in all_rows:
        d = date.fromisoformat(r["payment_date"])
        daily[d.isoformat()] = round(daily.get(d.isoformat(), 0) + r["amount"], 2)
        key_m = d.strftime("%Y-%m")
        monthly[key_m] = round(monthly.get(key_m, 0) + r["amount"], 2)
        yearly[str(d.year)] = round(yearly.get(str(d.year), 0) + r["amount"], 2)
    days = [(today - timedelta(days=n)).isoformat() for n in range(30, -1, -1)]
    months = []
    cursor = today.replace(day=1)
    for _ in range(12):
        months.append(cursor.strftime("%Y-%m"))
        cursor = (cursor - timedelta(days=1)).replace(day=1)
    months.reverse()
    return {
        "daily": [{"period": d, "amount": daily.get(d, 0)} for d in days],
        "monthly": [{"period": m, "amount": monthly.get(m, 0)} for m in months],
        "yearly": [{"period": y, "amount": v} for y, v in sorted(yearly.items())],
    }


def drill_rows(metric, f):
    today = date.today()
    if metric == "collected_today":
        return statement_rows(f, today, today), STATEMENT_COLUMNS
    if metric == "payments_today":
        return statement_rows(f, today, today), STATEMENT_COLUMNS
    if metric == "collected_month":
        return statement_rows(f, today.replace(day=1), today), STATEMENT_COLUMNS
    if metric == "collected_year":
        return statement_rows(f, today.replace(day=1).replace(month=1), today), STATEMENT_COLUMNS
    if metric == "pending_all":
        return pending_rows(f), PENDING_COLUMNS
    if metric == "overdue":
        return [r for r in pending_rows(f) if r["status"] == "Overdue"], PENDING_COLUMNS
    if metric == "students_pending":
        return students_pending_rows(f), STUDENT_COLUMNS
    raise FilterError("Unknown card")


# ------------------------------------------------------------------ CSV
def to_csv(columns, rows):
    buf = io.StringIO()
    buf.write("\ufeff")  # byte order mark, so Excel reads accented names correctly
    writer = csv.writer(buf)
    writer.writerow([label for _, label in columns])
    for r in rows:
        writer.writerow([r.get(key, "") for key, _ in columns])
    return buf.getvalue()


def _export_columns(kind):
    return STATEMENT_COLUMNS if kind == "statement" else PENDING_COLUMNS


# ------------------------------------------------------------------ share
def _share_body(school_name, f, cards, report):
    today = date.today().strftime("%d %b %Y")
    c = cards
    lines = [
        f"Fee collection summary for {school_name}, {today}",
        f"Scope: {describe_filters(f)}",
        "",
        f"Collected today: ₹{c['collected_today']['value']:,.2f} from {c['collected_today']['count']} payment(s)",
        f"Collected this month: ₹{c['collected_month']['value']:,.2f}",
        f"Collected this year: ₹{c['collected_year']['value']:,.2f}",
        f"Pending fees: ₹{c['pending_all']['value']:,.2f} across {c['students_pending']['count']} student(s)",
        f"Overdue: ₹{c['overdue']['value']:,.2f} ({c['overdue']['count']} installment(s))",
        "",
        f"The attached file has the {report} details.",
    ]
    return "\n".join(lines)


def share_report(payload, school_name):
    kind = payload.get("kind") if payload.get("kind") in ("statement", "pending") else "statement"
    f = parse_filters(payload.get("filters") or {})
    raw_recipients = payload.get("recipients") or []
    recipients = []
    for value in raw_recipients:
        email = str(value or "").strip()
        if email and EMAIL_RE.match(email) and email not in recipients:
            recipients.append(email)
    if not recipients and not payload.get("in_app_only"):
        raise FilterError("Enter at least one valid email address")
    if len(recipients) > MAX_RECIPIENTS:
        raise FilterError(f"Share with at most {MAX_RECIPIENTS} recipients at once")

    data = summary(f)
    rows = statement_rows(f) if kind == "statement" else pending_rows(f)
    columns = _export_columns(kind)
    csv_bytes = to_csv(columns, rows).encode("utf-8")
    stamp = date.today().isoformat()
    filename = f"fee-{kind}-{stamp}.csv"
    body = _share_body(school_name, f, data["cards"], "payment statement" if kind == "statement" else "pending fee")
    custom = (payload.get("message") or "").strip()
    if custom:
        body = custom + "\n\n" + body
    subject = f"Fee {'collection' if kind == 'statement' else 'pending'} report, {school_name}, {stamp}"

    sent, failed = [], []
    for email in recipients:
        ok, error = send_school_notification(
            current_school_id(), email, subject, body, attachments=[(filename, csv_bytes, "text/csv")]
        )
        if ok:
            sent.append(email)
        else:
            failed.append({"email": email, "error": error})

    in_app = 0
    if payload.get("notify_in_app", True):
        seniors = Admin.query.filter(Admin.admin_type == "Super Admin", Admin.is_deleted.is_(False)).all()
        for admin in seniors:
            create_notification(
                user_id=admin.id, role="admin",
                title=f"Fee report shared: {describe_filters(f)}",
                message=body[:900], type="fee_report",
            )
            in_app += 1
    return {"sent": sent, "failed": failed, "in_app": in_app, "filename": filename, "rows": len(rows)}


# ------------------------------------------------------------------ views
class _FeeReportView(MethodView):
    decorators = [login_required]


class FeeReportSummaryAPI(_FeeReportView):
    def get(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        try:
            f = parse_filters(request.args)
        except FilterError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        return jsonify({"success": True, **summary(f)}), 200


class FeeReportStatementAPI(_FeeReportView):
    def get(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        try:
            f = parse_filters(request.args)
        except FilterError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        rows = statement_rows(f)
        if request.args.get("format") == "csv":
            return _csv_response(rows, STATEMENT_COLUMNS, "fee-statement")
        return jsonify({"success": True, "rows": rows, "total": _sum(rows)}), 200


class FeeReportPendingAPI(_FeeReportView):
    def get(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        try:
            f = parse_filters(request.args)
        except FilterError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        rows = pending_rows(f)
        if request.args.get("format") == "csv":
            return _csv_response(rows, PENDING_COLUMNS, "pending-fees")
        return jsonify({"success": True, "rows": rows, "total": round(sum(r["balance"] for r in rows), 2)}), 200


class FeeReportDrillAPI(_FeeReportView):
    def get(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        metric = request.args.get("metric", "")
        if metric not in DRILL_METRICS:
            return jsonify({"success": False, "error": "Unknown card"}), 400
        try:
            f = parse_filters(request.args)
        except FilterError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        rows, columns = drill_rows(metric, f)
        if request.args.get("format") == "csv":
            return _csv_response(rows, columns, metric)
        return jsonify({
            "success": True,
            "title": DRILL_METRICS[metric],
            "columns": [{"key": k, "label": l} for k, l in columns],
            "rows": rows,
        }), 200


class FeeReportShareAPI(_FeeReportView):
    def post(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        payload = request.get_json(silent=True) or {}
        try:
            result = share_report(payload, _school_name())
        except FilterError as exc:
            return jsonify({"success": False, "error": str(exc)}), 400
        except Exception:
            logger.exception("Sharing the fee report failed")
            return jsonify({"success": False, "error": "The report could not be shared. Try again."}), 500
        ok = not result["failed"] and bool(result["sent"] or result["in_app"])
        return jsonify({"success": ok, **result}), 200 if ok else 207


class FeeReportCollectorsAPI(_FeeReportView):
    """Staff who have recorded fee payments, for the "Collected by" filter."""

    def get(self):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        ids = [
            row[0]
            for row in db.session.query(FeePayment.received_by)
            .filter(FeePayment.school_id == current_school_id(), FeePayment.received_by.isnot(None))
            .distinct()
            .all()
        ]
        collectors = []
        for aid in ids:
            admin = db.session.get(Admin, aid)
            if admin:
                collectors.append({"id": admin.id, "name": f"{admin.first_name} {admin.last_name}".strip()})
        collectors.sort(key=lambda c: c["name"].lower())
        return jsonify({"success": True, "collectors": collectors}), 200


def _csv_response(rows, columns, name):
    from flask import Response
    filename = f"{name}-{date.today().isoformat()}.csv"
    return Response(
        to_csv(columns, rows),
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _school_name():
    """The school's name from the platform record (the school table lives on the platform database)."""
    try:
        from utils.tenant_routing import platform_school_snapshot
        school = platform_school_snapshot(current_school_id())
        if school and school.name:
            return school.name
    except Exception:
        logger.exception("Could not read the school name for a report")
    return "the school"


def register_fee_report_routes(app):
    base = "/api/accounts/fee-reports"
    app.add_url_rule(f"{base}/summary", view_func=FeeReportSummaryAPI.as_view("fee_report_summary"), methods=["GET"])
    app.add_url_rule(f"{base}/statement", view_func=FeeReportStatementAPI.as_view("fee_report_statement"), methods=["GET"])
    app.add_url_rule(f"{base}/pending", view_func=FeeReportPendingAPI.as_view("fee_report_pending"), methods=["GET"])
    app.add_url_rule(f"{base}/drilldown", view_func=FeeReportDrillAPI.as_view("fee_report_drilldown"), methods=["GET"])
    app.add_url_rule(f"{base}/share", view_func=FeeReportShareAPI.as_view("fee_report_share"), methods=["POST"])
    app.add_url_rule(f"{base}/collectors", view_func=FeeReportCollectorsAPI.as_view("fee_report_collectors"), methods=["GET"])
