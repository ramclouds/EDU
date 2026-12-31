import logging
from utils.database import OracleTime
from datetime import datetime, time
from flask import jsonify, request
from flask.views import MethodView
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from utils.auth import db, Teacher
from utils.timetable_periods_rules import validate_periods, to_hhmm
from utils.auth_middleware import login_required
from utils.rolePermissionManagement import permission_required
from utils.studentDetails import StudentAcademicRecord, AcademicClass, Division, Section
from utils.subjects import Subject
from utils.tenancy import (
    caller_can_access_student,
    caller_can_access_teacher,
    current_school_id as _current_school_id,
)

from io import BytesIO
from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import inch

logger = logging.getLogger(__name__)


def _parse_time(value):
    # Accept 'HH:MM' or 'HH:MM:SS' and return a datetime.time
    if isinstance(value, time):
        return value
    if not isinstance(value, str):
        raise ValueError("time must be a string like 09:00")
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(value.strip(), fmt).time()
        except ValueError:
            continue
    raise ValueError(f"invalid time: {value!r}")


# MODEL
class TimetableLecture(db.Model):
    __tablename__ = "timetable_lectures"

    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(
        db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True
    )
    academic_class_id = db.Column(
        db.Integer, db.ForeignKey("academic_classes.id"), nullable=False
    )

    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False)
    teacher_id = db.Column(db.Integer, db.ForeignKey("teachers.id"), nullable=False)
    day = db.Column(
        db.Enum("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
        nullable=False,
    )

    period_no = db.Column(db.Integer, nullable=False)
    start_time = db.Column(OracleTime, nullable=False)
    end_time = db.Column(OracleTime, nullable=False)
    room_no = db.Column(db.String(50))
    lecture_type = db.Column(db.String(30), default="Theory")
    remarks = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, server_default=db.func.now())
    updated_at = db.Column(
        db.DateTime, server_default=db.func.now(), onupdate=db.func.now()
    )

    __table_args__ = (
        db.UniqueConstraint(
            "academic_class_id", "day", "period_no", name="uq_class_period"
        ),
        db.UniqueConstraint("teacher_id", "day", "period_no", name="uq_teacher_period"),
    )


class TimetablePeriod(db.Model):
    """A school's time slot. Lectures take their start and end times from their period."""

    __tablename__ = "timetable_periods"

    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True)
    period_no = db.Column(db.Integer, nullable=False)
    label = db.Column(db.String(40), nullable=False)
    start_time = db.Column(OracleTime, nullable=False)
    end_time = db.Column(OracleTime, nullable=False)
    is_break = db.Column(db.Boolean, nullable=False, default=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    __table_args__ = (
        db.UniqueConstraint("school_id", "period_no", name="uq_timetable_period_no"),
    )


def _school_period(school_id, period_no):
    return TimetablePeriod.query.filter_by(school_id=school_id, period_no=period_no).first()


def _period_to_dict(period):
    return {
        "id": period.id,
        "period_no": period.period_no,
        "label": period.label,
        "start": period.start_time.strftime("%H:%M"),
        "end": period.end_time.strftime("%H:%M"),
        "is_break": bool(period.is_break),
        "sort_order": period.sort_order,
    }


class Timetable(db.Model):
    __tablename__ = "timetable"

    id = db.Column(db.Integer, primary_key=True)
    school_id = db.Column(
        db.Integer, db.ForeignKey("schools.id"), nullable=True, index=True
    )
    academic_class_id = db.Column(db.Integer, nullable=False)
    day = db.Column(
        db.Enum("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
        nullable=False,
    )

    start_time = db.Column(OracleTime, nullable=False)
    end_time = db.Column(OracleTime, nullable=False)
    subject_name = db.Column(db.String(50), nullable=False)
    teacher_id = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, server_default=db.func.now())


class TimetableOptionsAPI(MethodView):
    @permission_required("academic", "view")
    def get(self):
        try:
            school_id = _current_school_id()
            teachers = Teacher.query.filter_by(school_id=school_id).all()
            subjects = Subject.query.filter_by(school_id=school_id).all()
            classes = AcademicClass.query.filter_by(school_id=school_id).all()
            divisions = Division.query.filter_by(school_id=school_id).all()
            sections = Section.query.filter_by(school_id=school_id).all()

            # Create lookup maps
            division_map = {d.id: d.division_name for d in divisions}
            section_map = {s.id: s.section_name for s in sections}

            # Build class response
            classes_response = []

            for c in classes:
                division_name = division_map.get(c.division_id, "")
                section_name = section_map.get(c.section_id, "")

                display_name = "-".join(
                    filter(
                        None,
                        [
                            division_name,
                            section_name,
                        ],
                    )
                )

                classes_response.append(
                    {
                        "id": c.id,
                        "batch_id": c.batch_id,
                        "division_id": c.division_id,
                        "section_id": c.section_id,
                        # Keep old field for compatibility
                        "class_name": display_name or f"Class {c.id}",
                        # New field
                        "display_name": display_name or f"Class {c.id}",
                    }
                )

            return jsonify(
                {
                    "teachers": [
                        {
                            "id": t.id,
                            "first_name": t.first_name,
                            "last_name": t.last_name,
                        }
                        for t in teachers
                    ],
                    "subjects": [
                        {
                            "id": s.id,
                            "subject_name": s.subject_name,
                        }
                        for s in subjects
                    ],
                    "classes": classes_response,
                    "divisions": [
                        {
                            "id": d.id,
                            "division_name": d.division_name,
                        }
                        for d in divisions
                    ],
                    "sections": [
                        {
                            "id": s.id,
                            "section_name": s.section_name,
                        }
                        for s in sections
                    ],
                    "rooms": [],
                    "batches": [],
                }
            )

        except Exception:
            logger.exception("Failed to load timetable options")

            return (
                jsonify({"error": "Internal server error"}),
                500,
            )


# Create Lecture API
class TimetableLectureAPI(MethodView):

    @permission_required("academic", "create")
    def post(self):

        data = request.get_json()
        teacher_id = data["teacher_id"]
        academic_class_id = data["academic_class_id"]
        subject_id = data["subject_id"]
        day = data["day"]
        period_no = data["period_no"]
        school_id = _current_school_id()

        try:
            period_no = int(period_no)
        except (TypeError, ValueError):
            return jsonify({"error": "Choose a period"}), 400
        period = _school_period(school_id, period_no)
        if period is None:
            return jsonify({"error": f"Period {period_no} is not defined. Add it under Periods first."}), 400
        if period.is_break:
            return jsonify({"error": f"{period.label} is a break and cannot hold a lecture"}), 400
        start_time, end_time = period.start_time, period.end_time

        # Every referenced row must belong to the caller's school. Without
        if not Teacher.query.filter_by(id=teacher_id, school_id=school_id).first():
            return jsonify({"error": "Teacher not found"}), 404
        if not AcademicClass.query.filter_by(
            id=academic_class_id, school_id=school_id
        ).first():
            return jsonify({"error": "Class not found"}), 404
        if not Subject.query.filter_by(id=subject_id, school_id=school_id).first():
            return jsonify({"error": "Subject not found"}), 404

        # Teacher Conflict (scoped to this school)
        teacher_conflict = TimetableLecture.query.filter_by(
            school_id=school_id, teacher_id=teacher_id, day=day, period_no=period_no
        ).first()

        if teacher_conflict:
            return jsonify({"error": "Teacher already assigned"}), 400

        # Class Conflict (scoped to this school)
        class_conflict = TimetableLecture.query.filter_by(
            school_id=school_id,
            academic_class_id=academic_class_id,
            day=day,
            period_no=period_no,
        ).first()

        if class_conflict:
            return jsonify({"error": "Class already occupied"}), 400

        lecture = TimetableLecture(
            school_id=school_id,
            academic_class_id=academic_class_id,
            teacher_id=teacher_id,
            subject_id=subject_id,
            day=day,
            period_no=period_no,
            start_time=start_time,
            end_time=end_time,
            room_no=data.get("room_no"),
            lecture_type=data.get("lecture_type", "Theory"),
            remarks=data.get("remarks"),
        )

        db.session.add(lecture)
        db.session.commit()

        return jsonify({"message": "Lecture created successfully"}), 201

    @permission_required("academic", "delete")
    def delete(self, lecture_id):

        lecture = TimetableLecture.query.filter_by(
            id=lecture_id, school_id=_current_school_id()
        ).first()

        if not lecture:
            return jsonify({"error": "Lecture not found"}), 404

        try:

            db.session.delete(lecture)
            db.session.commit()
            return jsonify({"message": "Lecture deleted"}), 200

        except Exception as e:

            db.session.rollback()
            return jsonify({"error": "Internal server error"}), 500

    @permission_required("academic", "edit")
    def put(self, lecture_id):

        school_id = _current_school_id()
        lecture = TimetableLecture.query.filter_by(
            id=lecture_id, school_id=school_id
        ).first()

        if not lecture:
            return jsonify({"error": "Lecture not found"}), 404

        data = request.get_json()

        if not Teacher.query.filter_by(
            id=data["teacher_id"], school_id=school_id
        ).first():
            return jsonify({"error": "Teacher not found"}), 404
        if not Subject.query.filter_by(
            id=data["subject_id"], school_id=school_id
        ).first():
            return jsonify({"error": "Subject not found"}), 404

        conflict = TimetableLecture.query.filter(
            TimetableLecture.school_id == school_id,
            TimetableLecture.id != lecture_id,
            TimetableLecture.teacher_id == data["teacher_id"],
            TimetableLecture.day == data["day"],
            TimetableLecture.period_no == data["period_no"],
        ).first()

        if conflict:
            return jsonify({"error": "Teacher already occupied"}), 400

        lecture.teacher_id = data["teacher_id"]
        lecture.subject_id = data["subject_id"]
        lecture.day = data["day"]
        try:
            period_no = int(data["period_no"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"error": "Choose a period"}), 400
        period = _school_period(school_id, period_no)
        if period is None:
            return jsonify({"error": f"Period {period_no} is not defined. Add it under Periods first."}), 400
        if period.is_break:
            return jsonify({"error": f"{period.label} is a break and cannot hold a lecture"}), 400
        lecture.period_no = period_no
        lecture.start_time = period.start_time
        lecture.end_time = period.end_time
        lecture.room_no = data.get("room_no")
        lecture.remarks = data.get("remarks")
        lecture.lecture_type = data.get("lecture_type")

        db.session.commit()
        return jsonify({"message": "Lecture updated"})


class TimetablePeriodsAPI(MethodView):
    """GET: the school's periods. PUT: replace the whole list (validated as one set)."""

    @permission_required("academic", "view")
    def get(self):
        school_id = _current_school_id()
        periods = TimetablePeriod.query.filter_by(school_id=school_id).order_by(
            TimetablePeriod.sort_order, TimetablePeriod.start_time
        ).all()
        return jsonify({"success": True, "periods": [_period_to_dict(p) for p in periods]}), 200

    @permission_required("academic", "edit")
    def put(self):
        school_id = _current_school_id()
        data = request.get_json(silent=True) or {}
        rows, errors = validate_periods(data.get("periods"))
        if errors:
            return jsonify({"success": False, "error": errors[0], "errors": errors}), 400

        new_numbers = {r["period_no"] for r in rows}
        blocked = (
            db.session.query(TimetableLecture.period_no, func.count(TimetableLecture.id))
            .filter(
                TimetableLecture.school_id == school_id,
                ~TimetableLecture.period_no.in_(new_numbers),
            )
            .group_by(TimetableLecture.period_no)
            .all()
        )
        if blocked:
            numbers = ", ".join(str(no) for no, _ in sorted(blocked))
            return jsonify({
                "success": False,
                "error": f"Periods {numbers} still have lectures. Remove those lectures, or keep those period numbers.",
            }), 409

        try:
            existing = {p.period_no: p for p in TimetablePeriod.query.filter_by(school_id=school_id).all()}
            for row in rows:
                period = existing.pop(row["period_no"], None) or TimetablePeriod(
                    school_id=school_id, period_no=row["period_no"]
                )
                period.label = row["label"]
                period.start_time = datetime.strptime(row["start"], "%H:%M").time()
                period.end_time = datetime.strptime(row["end"], "%H:%M").time()
                period.is_break = row["is_break"]
                period.sort_order = row["sort_order"]
                db.session.add(period)
                # Lectures keep the period's times in step with the definition. Their period
                # number does not change, so this cannot create a new clash.
                TimetableLecture.query.filter_by(
                    school_id=school_id, period_no=row["period_no"]
                ).update(
                    {
                        TimetableLecture.start_time: period.start_time,
                        TimetableLecture.end_time: period.end_time,
                    },
                    synchronize_session=False,
                )
            for unused in existing.values():  # no lectures use these, so they can go
                db.session.delete(unused)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            logger.exception("Saving timetable periods failed")
            return jsonify({"success": False, "error": "Could not save the periods"}), 500

        periods = TimetablePeriod.query.filter_by(school_id=school_id).order_by(
            TimetablePeriod.sort_order
        ).all()
        return jsonify({"success": True, "message": "Periods saved", "periods": [_period_to_dict(p) for p in periods]}), 200


class AdminTimetablePDFAPI(MethodView):

    @permission_required("academic", "view")
    def get(self):

        class_id = request.args.get("academic_class_id")
        rows = TimetableLecture.query.filter_by(
            academic_class_id=class_id, school_id=_current_school_id()
        ).all()

        ...


# Load Timetable API
class AdminTimetableAPI(MethodView):

    @permission_required("academic", "view")
    def get(self):

        academic_class_id = request.args.get("academic_class_id")
        school_id = _current_school_id()

        query = TimetableLecture.query.filter(
            TimetableLecture.school_id == school_id
        )

        if academic_class_id:
            query = query.filter_by(academic_class_id=academic_class_id)

        rows = query.order_by(TimetableLecture.day, TimetableLecture.period_no).all()

        response = []

        for row in rows:

            teacher = Teacher.query.filter_by(
                id=row.teacher_id, school_id=school_id
            ).first()
            subject = Subject.query.filter_by(
                id=row.subject_id, school_id=school_id
            ).first()

            response.append(
                {
                    "id": row.id,
                    "academic_class_id": row.academic_class_id,
                    "subject_id": row.subject_id,
                    "teacher_id": row.teacher_id,
                    "day": row.day,
                    "period_no": row.period_no,
                    "start_time": row.start_time.strftime("%H:%M"),
                    "end_time": row.end_time.strftime("%H:%M"),
                    "teacher_name": (
                        f"{teacher.first_name} {teacher.last_name}".strip()
                        if teacher
                        else None
                    ),
                    "subject_name": subject.subject_name if subject else "",
                    "room_no": row.room_no,
                    "lecture_type": row.lecture_type,
                    "remarks": row.remarks,
                }
            )

        return jsonify(response)


class StudentTimetableAPI(MethodView):
    @login_required
    def get(self, student_id):
        try:
            # VALIDATION
            try:
                student_id = int(student_id)
                if student_id <= 0:
                    return jsonify({"error": "Invalid student id"}), 400
            except (ValueError, TypeError):
                return jsonify({"error": "Student id must be an integer"}), 400

            # A student may view their own timetable; staff may view any
            allowed, _ = caller_can_access_student(student_id)
            if not allowed:
                return jsonify({"error": "Forbidden"}), 403

            # GET CURRENT CLASS
            record = StudentAcademicRecord.query.filter_by(
                student_id=student_id, is_current=True
            ).first()

            if not record:
                return jsonify({"error": "No academic record found"}), 404

            academic_class_id = record.academic_class_id

            # FETCH TIMETABLE
            rows = (
                TimetableLecture.query.filter_by(
                    academic_class_id=academic_class_id,
                    school_id=_current_school_id(),
                )
                .order_by(TimetableLecture.day, TimetableLecture.period_no)
                .all()
            )

            if not rows:
                return jsonify({"class_id": academic_class_id, "timetable": {}}), 200

            # FORMAT (FRONTEND READY)
            timetable = {}

            for r in rows:
                try:
                    day = r.day

                    if day not in timetable:
                        timetable[day] = []

                    subject = Subject.query.get(r.subject_id)
                    teacher = Teacher.query.get(r.teacher_id)

                    timetable[day].append(
                        {
                            "period": r.period_no,
                            "start_time": (
                                r.start_time.strftime("%H:%M") if r.start_time else None
                            ),
                            "end_time": (
                                r.end_time.strftime("%H:%M") if r.end_time else None
                            ),
                            "subject": (
                                subject.subject_name if subject else "Unknown Subject"
                            ),
                            "teacher_name": (
                                f"{teacher.first_name} {teacher.last_name}".strip()
                                if teacher
                                else "Not Assigned"
                            ),
                            "room": r.room_no,
                            "lecture_type": r.lecture_type,
                            "remarks": r.remarks,
                        }
                    )

                except Exception as e:
                    logger.warning(f"Skipping invalid timetable row: {e}")

            return jsonify({"class_id": academic_class_id, "timetable": timetable}), 200

        except SQLAlchemyError as db_err:
            logger.error(f"Database error: {db_err}")
            db.session.rollback()
            return jsonify({"error": "Database error occurred"}), 500

        except Exception as e:
            logger.exception(f"StudentTimetableAPI error: {e}")
            return jsonify({"error": "Something went wrong"}), 500


# TEACHER TIMETABLE API
class TeacherTimetableAPI(MethodView):

    @login_required
    def get(self, teacher_id):

        try:

            # VALIDATION
            try:
                teacher_id = int(teacher_id)

                if teacher_id <= 0:
                    return jsonify({"error": "Invalid teacher id"}), 400

            except (ValueError, TypeError):
                return jsonify({"error": "Teacher id must be integer"}), 400

            allowed, teacher = caller_can_access_teacher(teacher_id)
            if not allowed:
                return jsonify({"error": "Forbidden"}), 403

            if not teacher:
                return jsonify({"error": "Teacher not found"}), 404

            # FETCH TIMETABLE
            rows = (
                TimetableLecture.query.filter_by(
                    teacher_id=teacher_id, school_id=_current_school_id()
                )
                .order_by(TimetableLecture.day, TimetableLecture.period_no)
                .all()
            )

            if not rows:
                return jsonify({"teacher_id": teacher_id, "timetable": {}}), 200

            # FORMAT RESPONSE
            timetable = {}

            for r in rows:
                try:
                    day = r.day

                    if day not in timetable:
                        timetable[day] = []

                    # CLASS LOOKUP
                    academic = AcademicClass.query.get(r.academic_class_id)
                    class_name = None

                    if academic:
                        division = Division.query.get(academic.division_id)
                        section = Section.query.get(academic.section_id)

                        if division and section:
                            class_name = (
                                f"{division.division_name}-" f"{section.section_name}"
                            )

                    # SUBJECT LOOKUP
                    subject = Subject.query.get(r.subject_id)

                    timetable[day].append(
                        {
                            "day": r.day,
                            "class_name": class_name,
                            "subject": (
                                subject.subject_name if subject else "Unknown Subject"
                            ),
                            "start_time": (
                                r.start_time.strftime("%H:%M") if r.start_time else None
                            ),
                            "end_time": (
                                r.end_time.strftime("%H:%M") if r.end_time else None
                            ),
                            "period": r.period_no,
                            "room": r.room_no,
                            "lecture_type": (r.lecture_type or "Theory"),
                            "remarks": (r.remarks or ""),
                        }
                    )

                except Exception as row_err:
                    logger.warning(f"Skipping invalid timetable row: {row_err}")

            return jsonify({"teacher_id": teacher_id, "timetable": timetable}), 200

        except SQLAlchemyError as db_err:
            logger.error(f"Database error: {db_err}")
            db.session.rollback()

            return jsonify({"error": "Database error occurred"}), 500

        except Exception as e:
            logger.exception(f"TeacherTimetableAPI error: {e}")

            return jsonify({"error": "Something went wrong"}), 500


# DOWNLOAD PDF API
class DownloadTeacherTimetablePDFAPI(MethodView):

    @login_required
    def get(self, teacher_id):

        try:
            # VALIDATION
            try:

                teacher_id = int(teacher_id)

                if teacher_id <= 0:
                    return jsonify({"error": "Invalid teacher id"}), 400

            except (ValueError, TypeError):

                return jsonify({"error": "Teacher id must be integer"}), 400

            # FETCH TEACHER
            allowed, teacher = caller_can_access_teacher(teacher_id)
            if not allowed:
                return jsonify({"error": "Forbidden"}), 403

            if not teacher:
                return jsonify({"error": "Teacher not found"}), 404

            # FETCH TIMETABLE
            rows = (
                TimetableLecture.query.filter_by(
                    teacher_id=teacher_id, school_id=_current_school_id()
                )
                .order_by(TimetableLecture.day, TimetableLecture.period_no)
                .all()
            )

            if not rows:
                return jsonify({"error": "No timetable found"}), 404

            # PDF BUFFER
            buffer = BytesIO()

            # PDF DOCUMENT
            doc = SimpleDocTemplate(
                buffer,
                pagesize=landscape(A4),
                rightMargin=20,
                leftMargin=20,
                topMargin=20,
                bottomMargin=20,
            )

            elements = []
            styles = getSampleStyleSheet()

            # TEACHER NAME
            teacher_name = " ".join(
                filter(
                    None, [teacher.first_name, teacher.middle_name, teacher.last_name]
                )
            )

            # TITLE
            title = Paragraph(
                f"<b>{teacher_name} - Weekly Timetable</b>", styles["Title"]
            )

            elements.append(title)
            elements.append(Spacer(1, 0.25 * inch))

            # DAY + PERIOD ORDER
            days_order = [
                "Monday",
                "Tuesday",
                "Wednesday",
                "Thursday",
                "Friday",
                "Saturday",
            ]

            periods_order = [1, 2, 3, 4, 5, 6]
            # CREATE LOOKUP
            timetable_map = {}

            for r in rows:
                try:
                    # CLASS NAME
                    academic = AcademicClass.query.get(r.academic_class_id)
                    class_name = "-"

                    if academic:

                        division = Division.query.get(academic.division_id)
                        section = Section.query.get(academic.section_id)

                        if division and section:

                            class_name = (
                                f"{division.division_name}-" f"{section.section_name}"
                            )

                    # SUBJECT NAME
                    subject = Subject.query.get(r.subject_id)
                    subject_name = subject.subject_name if subject else "-"

                    # CELL CONTENT
                    cell = (
                        f"{subject_name}\n\n"
                        f"{class_name}\n\n"
                        f"{r.start_time.strftime('%H:%M')} - "
                        f"{r.end_time.strftime('%H:%M')}\n\n"
                        f"Room {r.room_no or '-'}"
                    )

                    # EXTRA CLASS
                    if r.is_extra_class:
                        cell += "\n\nExtra Class"

                    # LAB
                    if r.is_lab:
                        cell += "\nLab"

                    timetable_map[(r.day, r.period_no)] = cell

                except Exception as row_err:

                    logger.warning(f"Skipping invalid row: {row_err}")

            # TABLE HEADER
            data = [
                [
                    "Day",
                    "Period 1",
                    "Period 2",
                    "Period 3",
                    "Period 4",
                    "Period 5",
                    "Period 6",
                ]
            ]

            # TABLE ROWS
            for day in days_order:
                row = [day]
                for period in periods_order:
                    row.append(timetable_map.get((day, period), ""))
                data.append(row)

            # CREATE TABLE
            table = Table(
                data, repeatRows=1, colWidths=[70, 100, 100, 100, 100, 100, 100]
            )

            # TABLE STYLE
            table.setStyle(
                TableStyle(
                    [
                        # HEADER
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, 0), 10),
                        # DAY COLUMN
                        ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#EEF2FF")),
                        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 1), (0, -1), 9),
                        # BODY
                        ("FONTNAME", (1, 1), (-1, -1), "Helvetica"),
                        ("FONTSIZE", (1, 1), (-1, -1), 8),
                        # ALIGN
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        # GRID
                        ("GRID", (0, 0), (-1, -1), 1, colors.grey),
                        # PADDING
                        ("TOPPADDING", (0, 0), (-1, -1), 10),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )

            elements.append(table)

            # BUILD PDF
            doc.build(elements)
            buffer.seek(0)

            # RETURN PDF
            return send_file(
                buffer,
                as_attachment=True,
                download_name=(f"teacher_{teacher_id}_timetable.pdf"),
                mimetype="application/pdf",
            )

        except SQLAlchemyError as db_err:

            logger.error(f"Database error: {db_err}")
            db.session.rollback()

            return jsonify({"error": "Database error occurred"}), 500

        except Exception as e:

            logger.exception(f"DownloadTeacherTimetablePDFAPI error: {e}")

            return jsonify({"error": "Internal server error"}), 500
