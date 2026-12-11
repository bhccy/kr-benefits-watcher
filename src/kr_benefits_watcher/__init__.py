"""Track Korean public benefit deadlines as D-Days and calendar events."""

from .models import Benefit, BenefitDataError, load_benefits, parse_benefits
from .tracker import (
    SOON_DAYS,
    days_left,
    effective_deadline,
    filter_benefits,
    group_by_category,
    is_expired,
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
    "group_by_category",
    "is_expired",
    "render_json",
    "render_markdown",
]

__version__ = "0.2.1"
