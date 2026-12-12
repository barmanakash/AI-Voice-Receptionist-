"""Shared validation helpers (time strings, phone numbers, interval checks)."""

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"  # 24-hour "HH:MM"
E164_PATTERN = r"^\+[1-9]\d{7,14}$"  # international phone format, e.g. +919876543210


def to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def sorted_non_overlapping(intervals: list) -> list:
    """Sort intervals (objects with .start/.end) and reject overlaps."""
    ordered = sorted(intervals, key=lambda i: to_minutes(i.start))
    for prev, cur in zip(ordered, ordered[1:]):
        if to_minutes(cur.start) < to_minutes(prev.end):
            raise ValueError("Time intervals overlap")
    return ordered
