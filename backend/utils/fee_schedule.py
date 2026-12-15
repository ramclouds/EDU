# FEE SCHEDULE RULES
#
# Pure functions only (no Flask / SQLAlchemy imports) so the same arithmetic is
# used by the preview endpoint, template creation and bulk apply, and can be
# unit tested on its own.
#
# A fee structure has one total amount per student and a plan type that decides
# how that total is split into dated installments:
#
#   Annual        one payment, due on the first due date
#   Midterm       two payments by default, six months apart
#   Monthly       twelve payments by default, one month apart
#   Installments  three payments by default, three months apart, or a custom list
#
# Every rule is validated here so a bad plan can never produce an installment
# schedule that does not add up to the total.

from datetime import date
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
import calendar

PLAN_TYPES = ("Annual", "Midterm", "Monthly", "Installments")

DEFAULT_COUNT = {"Annual": 1, "Midterm": 2, "Monthly": 12, "Installments": 3}
DEFAULT_INTERVAL_MONTHS = {"Annual": 0, "Midterm": 6, "Monthly": 1, "Installments": 3}
MAX_INSTALLMENTS = 60
CENT = Decimal("0.01")


class FeeScheduleError(ValueError):
    """Raised with a message that is safe to show to the accounts admin."""


def to_money(value):
    """Parse an amount into a Decimal rounded to paise. Raises FeeScheduleError."""
    try:
        amount = Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)
    except Exception:
        raise FeeScheduleError("Amount must be a number")
    return amount


def add_months(base, months):
    """Add calendar months to a date, clamping the day to the month's last day."""
    month_index = base.month - 1 + months
    year = base.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(base.day, last_day))


def split_total(total, count):
    """Split a total into `count` cent-exact parts. Any rounding remainder goes
    to the last part, so the parts always add back up to the total."""
    base = (total / count).quantize(CENT, rounding=ROUND_DOWN)
    parts = [base] * count
    parts[-1] = total - base * (count - 1)
    return parts


def _title_for(plan_type, index, count, due):
    if plan_type == "Annual":
        return "Annual fee"
    if plan_type == "Midterm":
        return f"Midterm {index} of {count}"
    if plan_type == "Monthly":
        return f"Monthly {index} of {count} ({due.strftime('%b %Y')})"
    return f"Installment {index} of {count}"


def build_schedule(plan_type, total, first_due, count=None, interval_months=None, items=None):
    """Return the installments for one student as a list of dicts:

        [{"sequence_no": 1, "title": "...", "amount": Decimal, "due_date": date}, ...]

    `items` is an optional custom list of {"amount", "due_date", "title"?}. When it is
    given it replaces the generated split, and its amounts must add up to `total`.
    """
    plan_type = str(plan_type or "").strip()
    if plan_type not in PLAN_TYPES:
        raise FeeScheduleError(f"Plan type must be one of: {', '.join(PLAN_TYPES)}")

    total = to_money(total)
    if total <= 0:
        raise FeeScheduleError("A valid amount is required")

    if not isinstance(first_due, date):
        raise FeeScheduleError("A valid first due date is required")

    if items:
        return _custom_schedule(plan_type, total, items)

    if plan_type == "Annual":
        count = 1
        interval_months = 0
    else:
        count = int(count) if count not in (None, "") else DEFAULT_COUNT[plan_type]
        interval_months = (
            int(interval_months)
            if interval_months not in (None, "")
            else DEFAULT_INTERVAL_MONTHS[plan_type]
        )

    if count < 1 or count > MAX_INSTALLMENTS:
        raise FeeScheduleError(f"Number of installments must be between 1 and {MAX_INSTALLMENTS}")
    if plan_type != "Annual" and count > 1 and interval_months < 1:
        raise FeeScheduleError("Interval between installments must be at least 1 month")
    if total < Decimal(count) * CENT:
        raise FeeScheduleError("Amount is too small to split into that many installments")

    parts = split_total(total, count)
    schedule = []
    for index, amount in enumerate(parts, start=1):
        due = add_months(first_due, (index - 1) * interval_months)
        schedule.append(
            {
                "sequence_no": index,
                "title": _title_for(plan_type, index, count, due),
                "amount": amount,
                "due_date": due,
            }
        )
    return schedule


def _custom_schedule(plan_type, total, items):
    if not isinstance(items, (list, tuple)):
        raise FeeScheduleError("Installments must be a list")
    if len(items) > MAX_INSTALLMENTS:
        raise FeeScheduleError(f"At most {MAX_INSTALLMENTS} installments are allowed")

    rows = []
    for index, raw in enumerate(items, start=1):
        if not isinstance(raw, dict):
            raise FeeScheduleError(f"Installment {index} is invalid")

        amount = to_money(raw.get("amount"))
        if amount <= 0:
            raise FeeScheduleError(f"Installment {index} needs an amount greater than 0")

        due = raw.get("due_date")
        if isinstance(due, str):
            try:
                due = date.fromisoformat(due)
            except ValueError:
                raise FeeScheduleError(f"Installment {index} has an invalid due date")
        if not isinstance(due, date):
            raise FeeScheduleError(f"Installment {index} needs a due date")

        title = str(raw.get("title") or "").strip() or _title_for(
            "Installments", index, len(items), due
        )
        rows.append({"amount": amount, "due_date": due, "title": title[:120]})

    if sum((r["amount"] for r in rows), Decimal("0")) != total:
        raise FeeScheduleError(
            "Installment amounts must add up exactly to the total amount"
        )

    # Installments are billed in due-date order.
    rows.sort(key=lambda r: r["due_date"])
    for index, row in enumerate(rows, start=1):
        row["sequence_no"] = index
    return rows


def schedule_total(schedule):
    return sum((row["amount"] for row in schedule), Decimal("0"))


def allocate_payment(open_balances, amount):
    """Split one payment across open installments, oldest first.

    `open_balances` is a list of (key, balance) in the order they should be paid.
    Returns [(key, amount_taken)], in the same order. Raises FeeScheduleError if the
    amount is more than everything still owed. Works in cents, so no float drift.
    """
    remaining = to_money(amount)
    if remaining <= 0:
        raise FeeScheduleError("A valid amount is required")

    owed = sum((to_money(balance) for _, balance in open_balances), Decimal("0"))
    if owed <= 0:
        raise FeeScheduleError("This student has no pending fees")
    if remaining > owed:
        raise FeeScheduleError(
            f"Amount exceeds the total pending fees of {owed:.2f}"
        )

    allocations = []
    for key, balance in open_balances:
        if remaining <= 0:
            break
        due = to_money(balance)
        if due <= 0:
            continue
        take = min(remaining, due)
        allocations.append((key, take))
        remaining -= take
    return allocations
