"""Pure tests for fee plans and payment allocation. No database needed.

Run from the backend folder:  python -m pytest tests/test_fee_schedule.py
or:                           python tests/test_fee_schedule.py
"""
import os
import sys
from datetime import date
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.fee_schedule import (  # noqa: E402
    FeeScheduleError,
    add_months,
    allocate_payment,
    build_schedule,
    schedule_total,
)


def test_annual_is_one_payment():
    s = build_schedule("Annual", 12000, date(2026, 6, 10))
    assert len(s) == 1 and s[0]["amount"] == Decimal("12000.00")


def test_midterm_two_payments_six_months_apart():
    s = build_schedule("Midterm", 10000, date(2026, 6, 10))
    assert [x["due_date"] for x in s] == [date(2026, 6, 10), date(2026, 12, 10)]
    assert schedule_total(s) == Decimal("10000.00")


def test_monthly_remainder_goes_to_last_installment():
    s = build_schedule("Monthly", 1000, date(2026, 1, 5))
    assert len(s) == 12 and schedule_total(s) == Decimal("1000.00")
    assert s[0]["amount"] == Decimal("83.33") and s[-1]["amount"] == Decimal("83.37")
    assert s[11]["due_date"] == date(2026, 12, 5)


def test_month_end_clamps_to_last_day():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)


def test_installments_default_three_quarters():
    s = build_schedule("Installments", 3000, date(2026, 4, 1))
    assert [x["due_date"] for x in s] == [date(2026, 4, 1), date(2026, 7, 1), date(2026, 10, 1)]


def test_custom_installments_sorted_and_numbered():
    s = build_schedule("Installments", 1500, date(2026, 4, 1), items=[
        {"amount": 500, "due_date": "2026-09-01"},
        {"amount": "1000", "due_date": "2026-05-01", "title": "Part A"},
    ])
    assert s[0]["title"] == "Part A" and s[0]["sequence_no"] == 1
    assert s[1]["due_date"] == date(2026, 9, 1)


def test_custom_installments_must_add_up():
    for items in (
        [{"amount": 500, "due_date": "2026-09-01"}],
        [{"amount": 0, "due_date": "2026-09-01"}],
        [{"amount": 1500, "due_date": "not-a-date"}],
    ):
        try:
            build_schedule("Installments", 1500, date(2026, 4, 1), items=items)
        except FeeScheduleError:
            continue
        raise AssertionError(f"accepted bad installments: {items}")


def test_bad_inputs_rejected():
    bad = [
        ("Weekly", 100, date(2026, 1, 1)),
        ("Annual", 0, date(2026, 1, 1)),
        ("Monthly", 100, None),
        ("Monthly", 100, date(2026, 1, 1), 99),
        ("Monthly", 100, date(2026, 1, 1), 3, 0),
        ("Monthly", 0.02, date(2026, 1, 1), 5),
    ]
    for args in bad:
        try:
            build_schedule(*args)
        except FeeScheduleError:
            continue
        raise AssertionError(f"accepted bad input: {args}")


def test_awkward_totals_always_reconcile():
    for total in ("999.99", "1234.57", "0.05"):
        for n in (1, 2, 3, 7, 12):
            try:
                s = build_schedule("Monthly", total, date(2026, 1, 1), count=n)
            except FeeScheduleError:
                continue  # too small to split; correctly refused
            assert schedule_total(s) == Decimal(total), (total, n)


def test_partial_payment_spans_installments_in_order():
    r = allocate_payment([("a", 1000), ("b", 1000), ("c", 1000)], 1500)
    assert r == [("a", Decimal("1000.00")), ("b", Decimal("500.00"))]


def test_allocation_skips_zero_balances():
    assert allocate_payment([("a", 0), ("b", 200)], 150) == [("b", Decimal("150.00"))]


def test_allocation_rejects_overpayment_and_empty():
    for rows, amount in (([("a", 100)], 100.01), ([("a", 0)], 10)):
        try:
            allocate_payment(rows, amount)
        except FeeScheduleError:
            continue
        raise AssertionError("accepted invalid payment")


def test_allocation_float_balances_reconcile_in_cents():
    r = allocate_payment([("a", 0.1), ("b", 0.2)], 0.3)
    assert sum(t for _, t in r) == Decimal("0.30")


if __name__ == "__main__":
    passed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            passed += 1
    print(f"{passed} fee tests passed")
