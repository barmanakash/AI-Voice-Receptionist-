"""Shared validation helpers (time strings, phone numbers, interval checks)."""
import re

TIME_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"  # 24-hour "HH:MM"
E164_PATTERN = r"^\+[1-9]\d{7,14}$"  # international phone format, e.g. +919876543210


def to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


_PHONE_SEPARATORS = re.compile(r"[\s\-().]")


def normalize_phone(raw: str) -> str:
    """Turn a phone number as a caller says it into E.164, or raise ValueError.

    Accepts international numbers (+91 98765 43210, 0091...) and Indian local formats:
    10-digit mobiles starting 6-9, a leading 0 (STD) before 10 digits, or a bare 91 prefix.
    Anything else is rejected rather than guessed, so a wrong number is never saved.
    """
    cleaned = _PHONE_SEPARATORS.sub("", (raw or "").strip())
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    if cleaned.startswith("+"):
        candidate = cleaned
    elif not cleaned.isascii() or not cleaned.isdigit():
        raise ValueError("Not a valid phone number")
    elif len(cleaned) == 10 and cleaned[0] in "6789":
        candidate = "+91" + cleaned
    elif len(cleaned) == 11 and cleaned[0] == "0" and cleaned[1] != "0":
        candidate = "+91" + cleaned[1:]
    elif len(cleaned) == 12 and cleaned.startswith("91") and cleaned[2] in "6789":
        candidate = "+" + cleaned
    else:
        raise ValueError("Not a valid phone number")
    if not re.fullmatch(E164_PATTERN, candidate):
        raise ValueError("Not a valid phone number")
    return candidate


def sorted_non_overlapping(intervals: list) -> list:
    """Sort intervals (objects with .start/.end) and reject overlaps."""
    ordered = sorted(intervals, key=lambda i: to_minutes(i.start))
    for prev, cur in zip(ordered, ordered[1:]):
        if to_minutes(cur.start) < to_minutes(prev.end):
            raise ValueError("Time intervals overlap")
    return ordered
