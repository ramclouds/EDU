"""Staff and student profiles for the Accounts dashboard, with the actions people need.

Staff profile: identity, salary and payslips, bank details (account number encrypted), attendance
(teachers), and status. Student profile: identity, fee position, payments, and reminders.
Only accounts staff can read these; changing bank details or status needs write access.
"""
import logging
import re
from datetime import date, datetime, timedelta

from flask import jsonify, request
from flask.views import MethodView
from sqlalchemy import func

from utils import secret_box
from utils.accounts import (
    FeeInstallment,
    FeePayment,
    Payslip,
    SalaryStructure,
    _resolve_staff_person,
    _student_class_details,
    authorize_accounts_admin,
    current_school_id,
    serialize_payslip,
)
from utils.auth import Student, db
from utils.auth_middleware import login_required
from utils.Notifications import create_notification

logger = logging.getLogger(__name__)
STAFF_STATUSES = ("Active", "Suspended", "Inactive")
BANK_KEY_ENV = "DB_CREDENTIAL_ENCRYPTION_KEY"


class StaffBankAccount(db.Model):
    """Bank details for a teacher or staff member. The account number is stored encrypted."""

    __tablename__ = "staff_bank_accounts"
    __table_args__ = (db.UniqueConstraint("school_id", "record_type", "record_id", name="uq_staff_bank"),)

    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(db.Integer, nullable=False, index=True)
    record_type = db.Column(db.String(20), nullable=False)
    record_id = db.Column(db.Integer, nullable=False)
    bank_name = db.Column(db.String(120))
    account_holder = db.Column(db.String(120))
    account_number_enc = db.Column(db.String(4000))
    account_last4 = db.Column(db.String(4))
    ifsc = db.Column(db.String(20))
    branch = db.Column(db.String(120))
    updated_by = db.Column(db.Integer)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


def _initials(name):
    parts = [p for p in re.split(r"\s+", (name or "").strip()) if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def _money(v):
    return float(v or 0)


def _person_block(person):
    return {
        "record_type": person["record_type"],
        "id": person["id"],
        "name": person["name"],
        "staff_code": person["staff_code"],
        "designation": person.get("designation"),
        "department": person.get("department"),
        "email": person.get("email"),
        "mobile": person.get("mobile"),
        "status": person.get("status") or "Active",
        "initials": _initials(person["name"]),
    }


def _salary_block(record_type, record_id):
    structure = (
        SalaryStructure.query.filter(
            SalaryStructure.school_id == current_school_id(),
            SalaryStructure.record_type == record_type,
            SalaryStructure.record_id == record_id,
            (SalaryStructure.is_current == True),
        )
        .order_by(SalaryStructure.effective_from.desc())
        .first()
    )
    if not structure:
        return None
    return {
        "basic": _money(structure.basic),
        "hra": _money(structure.hra),
        "da": _money(structure.da),
        "conveyance_allowance": _money(structure.conveyance_allowance),
        "medical_allowance": _money(structure.medical_allowance),
        "other_allowance": _money(structure.other_allowance),
        "provident_fund": _money(structure.provident_fund),
        "professional_tax": _money(structure.professional_tax),
        "income_tax": _money(structure.income_tax),
        "other_deduction": _money(structure.other_deduction),
        "gross": _money(structure.gross()),
        "deductions": _money(structure.total_deductions()),
        "net": _money(structure.net()),
        "effective_from": structure.effective_from.isoformat() if structure.effective_from else None,
    }


def _bank_block(record_type, record_id):
    row = StaffBankAccount.query.filter_by(
        school_id=current_school_id(), record_type=record_type, record_id=record_id
    ).first()
    if not row:
        return None
    return {
        "bank_name": row.bank_name,
        "account_holder": row.account_holder,
        "account_masked": f"•••• {row.account_last4}" if row.account_last4 else None,
        "ifsc": row.ifsc,
        "branch": row.branch,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def _attendance_block(record_type, record_id):
    if record_type != "teacher":
        return {"available": False, "note": "Attendance is recorded for teachers only."}
    from utils.attendance import TeacherAttendance

    today = date.today()
    month_start = today.replace(day=1)
    window_start = today - timedelta(days=30)

    def counts(start):
        rows = (
            db.session.query(TeacherAttendance.status, func.count(TeacherAttendance.id))
            .filter(
                TeacherAttendance.school_id == current_school_id(),
                TeacherAttendance.teacher_id == record_id,
                TeacherAttendance.attendance_date >= start,
                TeacherAttendance.attendance_date <= today,
            )
            .group_by(TeacherAttendance.status)
            .all()
        )
        c = {"Present": 0, "Absent": 0, "Late": 0}
        for status, n in rows:
            c[status] = n
        total = sum(c.values())
        percent = round(100.0 * (c["Present"] + c["Late"]) / total, 1) if total else None
        return {**c, "total": total, "attendance_percent": percent}

    recent = (
        TeacherAttendance.query.filter(
            TeacherAttendance.school_id == current_school_id(),
            TeacherAttendance.teacher_id == record_id,
        )
        .order_by(TeacherAttendance.attendance_date.desc())
        .limit(10)
        .all()
    )
    return {
        "available": True,
        "this_month": counts(month_start),
        "last_30_days": counts(window_start),
        "recent": [
            {"date": r.attendance_date.isoformat(), "status": r.status, "reason": r.reason or ""} for r in recent
        ],
    }


class StaffProfileAPI(MethodView):
    decorators = [login_required]

    def get(self, record_type, record_id):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        person = _resolve_staff_person(record_type, record_id)
        if not person:
            return jsonify({"success": False, "error": "Staff member not found"}), 404
        payslips = (
            Payslip.query.filter(
                Payslip.school_id == current_school_id(),
                Payslip.record_type == record_type,
                Payslip.record_id == record_id,
            )
            .order_by(Payslip.year.desc(), Payslip.month.desc())
            .limit(12)
            .all()
        )
        return jsonify({
            "success": True,
            "person": _person_block(person),
            "salary": _salary_block(record_type, record_id),
            "payslips": [serialize_payslip(p) for p in payslips],
            "bank": _bank_block(record_type, record_id),
            "attendance": _attendance_block(record_type, record_id),
        }), 200


class StaffBankAPI(MethodView):
    decorators = [login_required]

    def put(self, record_type, record_id):
        _, err = authorize_accounts_admin("write")
        if err:
            return err
        if not _resolve_staff_person(record_type, record_id):
            return jsonify({"success": False, "error": "Staff member not found"}), 404
        data = request.get_json(silent=True) or {}
        bank_name = (data.get("bank_name") or "").strip()
        holder = (data.get("account_holder") or "").strip()
        number = re.sub(r"\s+", "", str(data.get("account_number") or ""))
        ifsc = (data.get("ifsc") or "").strip().upper()
        branch = (data.get("branch") or "").strip()
        if not bank_name or not holder:
            return jsonify({"success": False, "error": "Bank name and account holder are required."}), 400
        if not re.fullmatch(r"\d{6,18}", number):
            return jsonify({"success": False, "error": "Account number must be 6 to 18 digits."}), 400
        if ifsc and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc):
            return jsonify({"success": False, "error": "IFSC must look like HDFC0001234."}), 400
        try:
            encrypted = secret_box.encrypt(number, key_env=BANK_KEY_ENV)
        except secret_box.SecretKeyMissing:
            return jsonify({"success": False, "error": "Bank details cannot be saved until the server key is configured."}), 503

        row = StaffBankAccount.query.filter_by(
            school_id=current_school_id(), record_type=record_type, record_id=record_id
        ).first()
        if not row:
            row = StaffBankAccount(school_id=current_school_id(), record_type=record_type, record_id=record_id)
            db.session.add(row)
        row.bank_name = bank_name[:120]
        row.account_holder = holder[:120]
        row.account_number_enc = encrypted
        row.account_last4 = number[-4:]
        row.ifsc = ifsc[:20]
        row.branch = branch[:120]
        row.updated_by = getattr(request.user, "id", None)
        db.session.commit()
        return jsonify({"success": True, "bank": _bank_block(record_type, record_id)}), 200


class StaffStatusAPI(MethodView):
    decorators = [login_required]

    def put(self, record_type, record_id):
        _, err = authorize_accounts_admin("write")
        if err:
            return err
        data = request.get_json(silent=True) or {}
        status = data.get("status")
        if status not in STAFF_STATUSES:
            return jsonify({"success": False, "error": "Status must be Active, Suspended or Inactive."}), 400
        from utils.auth import Teacher

        if record_type == "teacher":
            person = db.session.get(Teacher, record_id)
        elif record_type == "staff":
            from utils.auth import NonTeachingStaff

            person = db.session.get(NonTeachingStaff, record_id)
        else:
            person = None
        if not person or getattr(person, "school_id", None) != current_school_id():
            return jsonify({"success": False, "error": "Staff member not found"}), 404
        person.status = status
        db.session.commit()
        return jsonify({"success": True, "status": status}), 200


def _student_summary(student_id):
    installments = FeeInstallment.query.filter(
        FeeInstallment.school_id == current_school_id(),
        FeeInstallment.student_id == student_id,
        FeeInstallment.status != "Waived",
    ).all()
    billed = sum(i.net_payable() for i in installments)
    paid = sum(float(i.paid_amount or 0) for i in installments)
    pending = sum(i.balance() for i in installments)
    open_rows = [i for i in installments if i.balance() > 0]
    overdue = [i for i in open_rows if i.status == "Overdue"]
    next_due = min((i.due_date for i in open_rows if i.due_date), default=None)
    return {
        "total_billed": round(billed, 2),
        "total_paid": round(paid, 2),
        "total_pending": round(pending, 2),
        "open_installments": len(open_rows),
        "overdue_installments": len(overdue),
        "next_due_date": next_due.isoformat() if next_due else None,
    }


class StudentProfileAPI(MethodView):
    decorators = [login_required]

    def get(self, student_id):
        _, err = authorize_accounts_admin("read")
        if err:
            return err
        student = db.session.get(Student, student_id)
        if not student or student.school_id != current_school_id():
            return jsonify({"success": False, "error": "Student not found"}), 404
        details = _student_class_details(student_id) or {}
        payments = (
            FeePayment.query.filter(
                FeePayment.school_id == current_school_id(),
                FeePayment.student_id == student_id,
                FeePayment.status == "Success",
            )
            .order_by(FeePayment.paid_at.desc(), FeePayment.id.desc())
            .limit(10)
            .all()
        )
        name = " ".join(p for p in [student.first_name, student.last_name] if p).strip()
        return jsonify({
            "success": True,
            "student": {
                "id": student.id,
                "student_id": student.student_id,
                "name": name,
                "initials": _initials(name),
                "class_name": details.get("class_name") or "Not assigned",
                "status": getattr(student, "status", None) or "Active",
                "email": getattr(student, "email", None),
                "mobile": getattr(student, "mobile", None),
                "guardian": getattr(student, "father_name", None) or getattr(student, "parent_name", None),
                "guardian_mobile": getattr(student, "father_mobile", None) or getattr(student, "parent_mobile", None),
            },
            "summary": _student_summary(student_id),
            "payments": [
                {
                    "id": p.id,
                    "paid_at": p.paid_at.isoformat() if p.paid_at else None,
                    "payment_date": p.payment_date.isoformat() if p.payment_date else None,
                    "receipt": p.receipt_number,
                    "amount": _money(p.amount),
                    "payment_mode": p.payment_mode,
                }
                for p in payments
            ],
        }), 200


class StudentReminderAPI(MethodView):
    decorators = [login_required]

    def post(self, student_id):
        _, err = authorize_accounts_admin("write")
        if err:
            return err
        student = db.session.get(Student, student_id)
        if not student or student.school_id != current_school_id():
            return jsonify({"success": False, "error": "Student not found"}), 404
        summary = _student_summary(student_id)
        if summary["total_pending"] <= 0:
            return jsonify({"success": False, "error": "This student has no pending fees to remind about."}), 400
        due = f" The next payment is due on {summary['next_due_date']}." if summary["next_due_date"] else ""
        create_notification(
            user_id=student.id,
            role="student",
            title="Fee payment reminder",
            message=f"You have ₹{summary['total_pending']:,.2f} pending in school fees.{due} Contact the accounts office to pay.",
            type="fee_reminder",
            student_id=student.id,
        )
        return jsonify({"success": True, "message": "Reminder sent to the student's dashboard."}), 200


def register_people_profile_routes(app):
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/profile",
        view_func=StaffProfileAPI.as_view("accounts_staff_profile"), methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/bank",
        view_func=StaffBankAPI.as_view("accounts_staff_bank"), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/accounts/staff/<string:record_type>/<int:record_id>/status",
        view_func=StaffStatusAPI.as_view("accounts_staff_status"), methods=["PUT"],
    )
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/profile",
        view_func=StudentProfileAPI.as_view("accounts_student_profile"), methods=["GET"],
    )
    app.add_url_rule(
        "/api/accounts/students/<int:student_id>/reminder",
        view_func=StudentReminderAPI.as_view("accounts_student_reminder"), methods=["POST"],
    )
