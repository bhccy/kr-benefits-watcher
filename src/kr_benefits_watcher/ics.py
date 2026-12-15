"""RFC 5545 (.ics) calendar export.

Deadlines become all-day events so they can be imported into Google Calendar,
Apple Calendar, Outlook or any other RFC 5545 client in one go.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Sequence

from .models import Benefit
from .tracker import effective_deadline

PRODID = "-//kr-benefits-watcher//Korean Benefits Deadline Tracker//KO"
DEFAULT_CALENDAR_NAME = "한국 정부 지원금 마감일"
UID_DOMAIN = "kr-benefits-watcher"
MAX_LINE_OCTETS = 75

_ESCAPE_RE = re.compile(r"[\r\n]+")


def escape_text(value: str) -> str:
    """Escape a TEXT value as RFC 5545 §3.3.11 requires."""
    escaped = value.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    # A plain replacement string would turn the escape into a real newline.
    return _ESCAPE_RE.sub(lambda _match: "\\n", escaped)


def fold_line(line: str, limit: int = MAX_LINE_OCTETS) -> str:
    """Fold a content line at ``limit`` octets without splitting a character.

    Continuation lines start with a single space, which counts toward the limit.
    """
    if len(line.encode("utf-8")) <= limit:
        return line
    chunks: list[str] = []
    current = ""
    current_bytes = 0
    budget = limit
    for char in line:
        size = len(char.encode("utf-8"))
        if current_bytes + size > budget:
            chunks.append(current)
            current = ""
            current_bytes = 0
            budget = limit - 1
        current += char
        current_bytes += size
    chunks.append(current)
    return "\r\n ".join(chunks)


def format_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def format_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _description(benefit: Benefit) -> str:
    parts = []
    if benefit.eligibility:
        parts.append(f"대상: {benefit.eligibility}")
    if benefit.source_org:
        parts.append(f"주관: {benefit.source_org}")
    if benefit.official_url:
        parts.append(f"안내: {benefit.official_url}")
    return " / ".join(parts)


def normalise_remind_days(remind_days: Iterable[int] | None) -> list[int]:
    """Clean the reminder offsets: whole days, 0 or more, no repeats, latest first."""
    days: list[int] = []
    for value in remind_days or ():
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"remind_days must be whole numbers, got {value!r}")
        if value < 0:
            raise ValueError(f"remind_days must be 0 or greater, got {value!r}")
        if value not in days:
            days.append(value)
    return sorted(days, reverse=True)


def _alarm_lines(benefit: Benefit, remind_days: Sequence[int]) -> list[str]:
    """DISPLAY alarms fired a few days before an all-day deadline."""
    lines: list[str] = []
    for days in remind_days:
        lines.extend(
            [
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                f"DESCRIPTION:{escape_text(f'{benefit.title} 마감')}",
                f"TRIGGER:-P{days}D",
                "END:VALARM",
            ]
        )
    return lines


def build_calendar(
    benefits: Iterable[Benefit],
    *,
    calendar_name: str = DEFAULT_CALENDAR_NAME,
    today: date | None = None,
    now: datetime | None = None,
    uid_domain: str = UID_DOMAIN,
    include_expired: bool = False,
    remind_days: Iterable[int] | None = None,
) -> str:
    """Build an .ics document holding one all-day event per dated deadline.

    Benefits without a deadline ("상시") cannot be placed on a calendar and are
    skipped, and a one-time deadline that already passed is left out unless
    ``include_expired`` is set. A calendar that already contains an event with
    the same UID is updated rather than duplicated by most clients.
    ``remind_days`` adds a DISPLAY alarm that many days before each deadline
    (0 = the day itself), so a phone calendar can warn before the date.
    """
    current = date.today() if today is None else today
    stamp = format_utc(now if now is not None else datetime.now(timezone.utc))
    reminders = normalise_remind_days(remind_days)

    dated: list[tuple[date, Benefit]] = []
    for benefit in benefits:
        deadline = effective_deadline(benefit, current)
        if deadline is None:
            continue
        if not include_expired and deadline < current:
            continue
        dated.append((deadline, benefit))
    dated.sort(key=lambda item: (item[0], item[1].title))

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape_text(calendar_name)}",
    ]

    for deadline, benefit in dated:
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{escape_text(f'{benefit.id}-{format_date(deadline)}@{uid_domain}')}",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{format_date(deadline)}",
                # DTEND of an all-day event is exclusive, so it is the next day.
                f"DTEND;VALUE=DATE:{format_date(deadline + timedelta(days=1))}",
                f"SUMMARY:{escape_text(f'{benefit.title} 마감')}",
            ]
        )
        description = _description(benefit)
        if description:
            lines.append(f"DESCRIPTION:{escape_text(description)}")
        if benefit.official_url:
            lines.append(f"URL:{benefit.official_url}")
        lines.append(f"CATEGORIES:{escape_text(benefit.category)}")
        lines.append("TRANSP:TRANSPARENT")
        if benefit.repeat_yearly:
            lines.append("RRULE:FREQ=YEARLY")
        lines.extend(_alarm_lines(benefit, reminders))
        lines.append("END:VEVENT")

    lines.append("END:VCALENDAR")

    body = "\r\n".join(fold_line(line) for line in lines) + "\r\n"
    return body


def write_calendar(
    path: str | Path,
    benefits: Sequence[Benefit],
    *,
    calendar_name: str = DEFAULT_CALENDAR_NAME,
    today: date | None = None,
    now: datetime | None = None,
    include_expired: bool = False,
    remind_days: Iterable[int] | None = None,
) -> Path:
    """Write ``build_calendar`` output to ``path`` (UTF-8, CRLF line endings)."""
    target = Path(path)
    if target.parent and not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    content = build_calendar(
        benefits,
        calendar_name=calendar_name,
        today=today,
        now=now,
        include_expired=include_expired,
        remind_days=remind_days,
    )
    target.write_bytes(content.encode("utf-8"))
    return target


def count_events(
    benefits: Iterable[Benefit], *, today: date | None = None, include_expired: bool = False
) -> int:
    current = date.today() if today is None else today
    total = 0
    for benefit in benefits:
        deadline = effective_deadline(benefit, current)
        if deadline is None:
            continue
        if not include_expired and deadline < current:
            continue
        total += 1
    return total
