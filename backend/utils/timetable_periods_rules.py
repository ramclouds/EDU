# Rules for a school's period times (the timetable's time slots). No database and no Flask,
# so they can be unit tested on their own. The API in utils/timetable.py applies them.
#
# A school defines its own periods, e.g. 1-hour periods, or 45-minute periods with breaks.
# Each period has a number (used by lectures), a label, a start and an end time.

import re

TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
MAX_PERIODS = 30
MIN_MINUTES = 5
MAX_MINUTES = 480
MAX_LABEL = 40


class PeriodError(ValueError):
    pass


def to_minutes(value):
    """'09:45' -> 585. Raises PeriodError for anything else."""
    text = str(value or "").strip()
    match = TIME_RE.match(text)
    if not match:
        raise PeriodError(f"Time '{text}' must look like 09:45 (24-hour)")
    return int(match.group(1)) * 60 + int(match.group(2))


def to_hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def validate_periods(rows):
    """Check a full set of periods. Returns (clean_rows, errors).

    clean_rows are sorted by start time, numbered in order of start time within the
    numbers given, and have "start" and "end" as HH:MM. errors is a list of messages.
    All rows are checked, so the user can fix them in one pass.
    """
    errors = []
    if not isinstance(rows, list) or not rows:
        return [], ["Add at least one period"]
    if len(rows) > MAX_PERIODS:
        return [], [f"A school can have at most {MAX_PERIODS} periods"]

    clean = []
    seen_numbers = set()
    for index, raw in enumerate(rows, start=1):
        if not isinstance(raw, dict):
            errors.append(f"Row {index} is invalid")
            continue
        try:
            number = int(raw.get("period_no"))
        except (TypeError, ValueError):
            errors.append(f"Row {index}: period number must be a whole number")
            continue
        if not 1 <= number <= MAX_PERIODS:
            errors.append(f"Row {index}: period number must be between 1 and {MAX_PERIODS}")
            continue
        if number in seen_numbers:
            errors.append(f"Period number {number} is used more than once")
            continue
        seen_numbers.add(number)

        label = str(raw.get("label") or "").strip() or ("Break" if raw.get("is_break") else f"Period {number}")
        if len(label) > MAX_LABEL:
            errors.append(f"Period {number}: label must be at most {MAX_LABEL} characters")
            continue

        try:
            start = to_minutes(raw.get("start"))
            end = to_minutes(raw.get("end"))
        except PeriodError as exc:
            errors.append(f"Period {number}: {exc}")
            continue
        if end <= start:
            errors.append(f"Period {number}: end time must be after the start time")
            continue
        duration = end - start
        if not MIN_MINUTES <= duration <= MAX_MINUTES:
            errors.append(f"Period {number}: a period must last between {MIN_MINUTES} and {MAX_MINUTES} minutes")
            continue

        clean.append({
            "period_no": number,
            "label": label,
            "start_min": start,
            "end_min": end,
            "is_break": bool(raw.get("is_break")),
        })

    # Overlaps: once the rows are in time order, each one must start after the previous ends.
    ordered = sorted(clean, key=lambda r: (r["start_min"], r["end_min"]))
    for previous, current in zip(ordered, ordered[1:]):
        if current["start_min"] < previous["end_min"]:
            errors.append(
                f"{current['label']} ({to_hhmm(current['start_min'])}-{to_hhmm(current['end_min'])}) overlaps "
                f"{previous['label']} ({to_hhmm(previous['start_min'])}-{to_hhmm(previous['end_min'])})"
            )

    result = []
    for position, row in enumerate(ordered, start=1):
        result.append({
            "period_no": row["period_no"],
            "label": row["label"],
            "start": to_hhmm(row["start_min"]),
            "end": to_hhmm(row["end_min"]),
            "is_break": row["is_break"],
            "sort_order": position,
        })
    return result, errors


def generate_periods(start, length_minutes, count, gap_minutes=0, first_number=1):
    """Rows for a regular timetable, e.g. 8 periods of 45 minutes from 08:00 with 5 minute gaps."""
    try:
        start_min = to_minutes(start)
        length = int(length_minutes)
        count = int(count)
        gap = int(gap_minutes or 0)
    except (TypeError, ValueError):
        raise PeriodError("Length, count and gap must be whole numbers")
    if count < 1 or count > MAX_PERIODS:
        raise PeriodError(f"Count must be between 1 and {MAX_PERIODS}")
    rows = []
    cursor = start_min
    for index in range(count):
        rows.append({
            "period_no": first_number + index,
            "label": f"Period {first_number + index}",
            "start": to_hhmm(cursor),
            "end": to_hhmm(cursor + length),
            "is_break": False,
        })
        cursor += length + gap
    return rows
