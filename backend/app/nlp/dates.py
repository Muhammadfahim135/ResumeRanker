"""Date ranges and durations. Months are integers counted from year 0, for easy arithmetic."""

import re
from datetime import date

_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january", "feb february", "mar march", "apr april", "may", "jun june",
            "jul july", "aug august", "sep sept september", "oct october", "nov november",
            "dec december",
        ),
        start=1,
    )
    for name in names.split()
}
_SEASONS = {"spring": 3, "summer": 6, "fall": 9, "autumn": 9, "winter": 12}
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|" \
         r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|spring|summer|fall|autumn|winter)"
_YEAR = r"(?:19[5-9]\d|20\d\d)"
_POINT = rf"(?:{MONTH}\.?,?\s*'?(?:{_YEAR}|\d\d)|(?:0?[1-9]|1[0-2])\s*[/.]\s*{_YEAR}|{_YEAR}\s*[/.-]\s*(?:0[1-9]|1[0-2])(?!\d)|{_YEAR})"
_NOW = r"(?:present|current(?:ly)?|now|today|ongoing|till date|to date|date)"
RANGE = re.compile(
    rf"\(?\b(?P<start>{_POINT})\s*(?:-|to|until|till|through)\s*(?P<end>{_POINT}|{_NOW})\b\)?",
    re.IGNORECASE,
)
SINCE = re.compile(rf"\(?\b(?:since|from)\s+(?P<start>{_POINT})\b\)?", re.IGNORECASE)
YEAR = re.compile(rf"\b{_YEAR}\b")


def current_month(today: date | None = None) -> int:
    today = today or date.today()
    return today.year * 12 + today.month - 1


def _parse_point(text: str) -> tuple[int, int | None] | None:
    """(year, month or None)"""
    text = text.lower().strip()
    word = re.search(r"[a-z]+", text)
    month = None
    if word:
        month = _SEASONS.get(word.group(0)) or _MONTHS.get(word.group(0))
    year_match = YEAR.search(text)
    if year_match:
        year = int(year_match.group(0))
        if month is None:
            rest = text.replace(year_match.group(0), "", 1)
            digits = re.search(r"\d{1,2}", rest)
            month = int(digits.group(0)) if digits else None
    else:
        digits = re.search(r"\d\d", text)
        if not digits:
            return None
        year = 2000 + int(digits.group(0))
        if year > date.today().year + 1:
            year -= 100
    if month is not None and not 1 <= month <= 12:
        month = None
    return year, month


def _iso(point: tuple[int, int | None]) -> str:
    return f"{point[0]}-{point[1]:02d}" if point[1] else str(point[0])


def find_range(line: str) -> tuple[str, str | None, bool, tuple[int, int]] | None:
    """(start, end, is_current, span) of the first date range in a line."""
    match = RANGE.search(line)
    if match:
        start = _parse_point(match["start"])
        if start is None:
            return None
        if re.fullmatch(_NOW, match["end"], re.IGNORECASE):
            return _iso(start), None, True, match.span()
        end = _parse_point(match["end"])
        if end is None or end[0] < start[0]:
            return None
        return _iso(start), _iso(end), False, match.span()
    match = SINCE.search(line)
    if match and (start := _parse_point(match["start"])):
        return _iso(start), None, True, match.span()
    return None


def month_index(value: str | None, *, is_end: bool = False) -> int | None:
    """Month number of "2020" or "2020-05". A bare end year counts to its first month, so
    "2019 - 2021" is two years."""
    if not value:
        return None
    year, _, month = value.partition("-")
    return int(year) * 12 + (int(month) - 1 if month else 0) + (1 if is_end and month else 0)


def interval(start: str | None, end: str | None, is_current: bool,
             today: date | None = None) -> tuple[int, int] | None:
    first = month_index(start)
    if first is None:
        return None
    now = current_month(today) + 1
    last = now if is_current else month_index(end, is_end=True)
    if last is None:
        return None
    if last == first:  # "2021 - 2021"
        last = first + 6
    return (first, min(last, now)) if first < min(last, now) else None


def covered_months(intervals: list[tuple[int, int]]) -> int:
    """Total months covered, counting overlapping jobs once."""
    total, reach = 0, None
    for start, end in sorted(intervals):
        if reach is None or start > reach:
            total += end - start
            reach = end
        elif end > reach:
            total += end - reach
            reach = end
    return total


def total_months(experience) -> int | None:
    """Months covered by a list of roles, or None when no role has usable dates."""
    spans = [s for e in experience if (s := interval(e.start, e.end, e.is_current))]
    return covered_months(spans) if spans else None
