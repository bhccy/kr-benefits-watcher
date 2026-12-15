"""Track Korean public benefit deadlines as D-Days and calendar events."""

from .ics import DEFAULT_CALENDAR_NAME, build_calendar, count_events, write_calendar
from .models import Benefit, BenefitDataError, load_benefits, parse_benefits
from .tracker import (
    SOON_DAYS,
    days_left,
    effective_deadline,
    filter_benefits,
    format_d_day,
    group_by_category,
    is_expired,
    matches_search,
    render_json,
    render_markdown,
)

__all__ = [
    "Benefit",
    "BenefitDataError",
    "load_benefits",
    "parse_benefits",
    "SOON_DAYS",
    "days_left",
    "effective_deadline",
    "filter_benefits",
    "format_d_day",
    "group_by_category",
    "is_expired",
    "matches_search",
    "render_json",
    "render_markdown",
    "DEFAULT_CALENDAR_NAME",
    "build_calendar",
    "count_events",
    "write_calendar",
]

__version__ = "0.3.0"
