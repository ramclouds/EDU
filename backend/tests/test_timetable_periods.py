"""Pure tests for period times. Run: python tests/test_timetable_periods.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.timetable_periods_rules import PeriodError, generate_periods, to_minutes, validate_periods  # noqa: E402


def row(no, start, end, label=None, is_break=False):
    return {"period_no": no, "start": start, "end": end, "label": label or f"Period {no}", "is_break": is_break}


def test_hour_periods_are_accepted_and_ordered_by_time():
    clean, errors = validate_periods([row(2, "10:00", "11:00"), row(1, "09:00", "10:00")])
    assert errors == []
    assert [r["period_no"] for r in clean] == [1, 2]
    assert [r["sort_order"] for r in clean] == [1, 2]


def test_half_hour_and_45_minute_periods_are_fine():
    clean, errors = validate_periods(generate_periods("08:00", 45, 6, gap_minutes=5))
    assert errors == []
    assert clean[0]["start"] == "08:00" and clean[0]["end"] == "08:45"
    assert clean[1]["start"] == "08:50"  # 5 minute gap


def test_break_can_be_defined_like_any_period():
    clean, errors = validate_periods([row(1, "09:00", "09:30"), row(2, "09:30", "09:45", "Lunch", True)])
    assert errors == [] and clean[1]["is_break"] is True and clean[1]["label"] == "Lunch"


def test_overlap_is_refused_with_both_names():
    _, errors = validate_periods([row(1, "09:00", "10:00"), row(2, "09:30", "10:30")])
    assert any("overlaps" in e and "Period 2" in e and "Period 1" in e for e in errors)


def test_end_must_follow_start_and_length_is_bounded():
    _, errors = validate_periods([row(1, "10:00", "09:00")])
    assert any("after the start" in e for e in errors)
    _, errors = validate_periods([row(1, "10:00", "10:02")])
    assert any("between 5 and 480" in e for e in errors)


def test_bad_time_and_number_are_reported_not_crashed():
    _, errors = validate_periods([row(1, "9am", "10:00")])
    assert any("24-hour" in e for e in errors)
    _, errors = validate_periods([row("x", "09:00", "10:00")])
    assert any("whole number" in e for e in errors)


def test_duplicate_and_out_of_range_numbers():
    _, errors = validate_periods([row(1, "09:00", "10:00"), row(1, "11:00", "12:00")])
    assert any("used more than once" in e for e in errors)
    _, errors = validate_periods([row(31, "09:00", "10:00")])
    assert any("between 1 and 30" in e for e in errors)


def test_empty_and_too_many():
    assert validate_periods([])[1]
    assert validate_periods([row(i, "00:00", "00:10") for i in range(1, 32)])[1]


def test_all_errors_reported_in_one_pass():
    _, errors = validate_periods([row(1, "10:00", "09:00"), row(2, "bad", "10:00")])
    assert len(errors) == 2


def test_generator_rejects_nonsense():
    try:
        generate_periods("08:00", 45, 0)
    except PeriodError:
        pass
    else:
        raise AssertionError("count 0 accepted")
    assert to_minutes("23:59") == 1439


if __name__ == "__main__":
    passed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            passed += 1
    print(f"{passed} period tests passed")
