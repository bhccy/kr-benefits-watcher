"""Data model for one Korean public benefit (지원금·혜택) entry.

The JSON shape a dataset is expected to follow::

    {"benefits": [
        {
          "id": "culture-nuri-card",
          "title": "문화누리카드 지원금 사용",
          "category": "문화",
          "deadline": "2026-12-31",
          "repeat_yearly": true,
          "eligibility": "6세 이상 기초생활수급자·차상위계층",
          "official_url": "https://www.mnuri.kr",
          "source_org": "한국문화예술위원회"
        }
    ]}

``deadline`` may be ``null`` for a benefit that is open all year and is
therefore treated as "상시" (ongoing, no fixed D-Day).

Any other key is rejected as an unknown field (with a "did you mean …?" hint
for a typo such as ``deadLine``) so a misspelled field cannot silently turn a
dated benefit into an ongoing one. The computed keys that
``kr-benefits list --format json`` adds (``effective_deadline``, ``days_left``,
``d_day``) are accepted and ignored so an export can be fed back in.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from difflib import get_close_matches
from pathlib import Path
from typing import Any, Iterable, Mapping


class BenefitDataError(ValueError):
    """Raised when a benefit dataset cannot be read, parsed or validated."""


#: Every key one benefit object may carry (kept in sync with ``Benefit``).
BENEFIT_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "category",
    "deadline",
    "repeat_yearly",
    "eligibility",
    "official_url",
    "source_org",
)

# Fields that ``kr-benefits list --format json`` adds and that are recomputed
# when the export is fed back in with ``--input``.
DERIVED_FIELDS: tuple[str, ...] = ("effective_deadline", "days_left", "d_day")

_ISO_DATE_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")


def parse_date(value: Any, *, field: str = "deadline") -> date | None:
    """Parse a ``YYYY-MM-DD`` value. ``None`` or ``""`` means "no fixed deadline".

    The shape is checked before ``date.fromisoformat`` so every supported Python
    reads a dataset the same way: 3.11+ alone would also accept ``20261231``.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not _ISO_DATE_RE.match(text):
        raise BenefitDataError(
            f"{field} must be an ISO date (YYYY-MM-DD) or null, got {value!r}"
        )
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise BenefitDataError(
            f"{field} is not a real calendar date: {value!r}"
        ) from exc


@dataclass(frozen=True)
class Benefit:
    """A single benefit, subsidy or refund whose deadline is worth tracking."""

    id: str
    title: str
    category: str
    deadline: date | None = None
    repeat_yearly: bool = False
    eligibility: str = ""
    official_url: str = ""
    source_org: str = ""

    def __post_init__(self) -> None:
        for name in ("id", "title", "category"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise BenefitDataError(f"{name!r} must be a non-empty string")
        if self.deadline is not None and not isinstance(self.deadline, date):
            raise BenefitDataError("'deadline' must be a datetime.date or None")
        if not isinstance(self.repeat_yearly, bool):
            raise BenefitDataError("'repeat_yearly' must be true or false")
        for name in ("eligibility", "official_url", "source_org"):
            if not isinstance(getattr(self, name), str):
                raise BenefitDataError(f"{name!r} must be a string")
        if self.official_url and not self.official_url.startswith(("http://", "https://")):
            raise BenefitDataError(
                f"'official_url' must start with http:// or https://, got {self.official_url!r}"
            )

    # ------------------------------------------------------------------ JSON
    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, index: int | None = None) -> "Benefit":
        """Build a benefit from one JSON object, reporting which entry failed."""
        where = f"entry #{index}" if index is not None else "entry"
        if not isinstance(data, Mapping):
            raise BenefitDataError(f"{where} must be a JSON object")
        unknown = [
            key
            for key in data
            if key not in BENEFIT_FIELDS and key not in DERIVED_FIELDS
        ]
        if unknown:
            raise BenefitDataError(f"{where}: {_unknown_field_message(unknown)}")
        try:
            return cls(
                id=data.get("id", ""),
                title=data.get("title", ""),
                category=data.get("category", ""),
                deadline=parse_date(data.get("deadline"), field=f"{where} deadline"),
                repeat_yearly=_as_bool(data.get("repeat_yearly", False), field=f"{where} repeat_yearly"),
                eligibility=_as_text(data.get("eligibility", "")),
                official_url=_as_text(data.get("official_url", "")),
                source_org=_as_text(data.get("source_org", "")),
            )
        except BenefitDataError as exc:
            message = str(exc)
            if where not in message:
                message = f"{where}: {message}"
            raise BenefitDataError(message) from exc

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "deadline": self.deadline.isoformat() if self.deadline is not None else None,
            "repeat_yearly": self.repeat_yearly,
            "eligibility": self.eligibility,
            "official_url": self.official_url,
            "source_org": self.source_org,
        }


def _as_text(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise BenefitDataError(f"expected a string, got {type(value).__name__}")
    return value.strip()


def _unknown_field_message(unknown: list[str]) -> str:
    """Name the unknown keys and point a typo (``deadLine``) at the real field."""
    choices = BENEFIT_FIELDS + DERIVED_FIELDS
    parts: list[str] = []
    for key in unknown:
        close = get_close_matches(str(key), choices, n=1, cutoff=0.6)
        if close:
            parts.append(f"{key!r} (did you mean {close[0]!r}?)")
        else:
            parts.append(repr(key))
    label = "unknown field" if len(unknown) == 1 else "unknown fields"
    return (
        f"{label}: "
        + ", ".join(parts)
        + " (allowed: "
        + ", ".join(BENEFIT_FIELDS)
        + ")"
    )


def _as_bool(value: Any, *, field: str) -> bool:
    if isinstance(value, bool):
        return value
    # Only a real integer 0/1; a float like 1.0 would slip through ``in (0, 1)``.
    if isinstance(value, int) and value in (0, 1):
        return bool(value)
    raise BenefitDataError(f"{field} must be true or false, got {value!r}")


def parse_benefits(raw: Any, *, source: str = "data") -> list[Benefit]:
    """Turn decoded JSON into validated benefits.

    Accepts either a bare array or an object with a ``benefits`` array, so a
    dataset can carry extra metadata (a notice, a generation date) alongside it.
    """
    items = raw.get("benefits") if isinstance(raw, Mapping) else raw
    if items is None:
        raise BenefitDataError(f"{source}: expected a 'benefits' array")
    if not isinstance(items, list):
        raise BenefitDataError(f"{source}: 'benefits' must be an array")

    benefits = [Benefit.from_dict(item, index=i) for i, item in enumerate(items, start=1)]

    seen: dict[str, int] = {}
    duplicates: set[str] = set()
    for benefit in benefits:
        if benefit.id in seen:
            duplicates.add(benefit.id)
        seen[benefit.id] = seen.get(benefit.id, 0) + 1
    if duplicates:
        raise BenefitDataError(
            f"{source}: duplicate id(s): {', '.join(sorted(duplicates))}"
        )
    return benefits


def load_benefits(path: str | Path) -> list[Benefit]:
    """Read and validate a benefit dataset from a JSON file."""
    file_path = Path(path)
    try:
        # utf-8-sig so a dataset saved by a Windows editor (BOM prefix) still loads.
        text = file_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise BenefitDataError(f"file not found: {file_path}") from exc
    except OSError as exc:
        raise BenefitDataError(f"cannot read {file_path}: {exc}") from exc
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BenefitDataError(
            f"{file_path}: invalid JSON ({exc.msg} at line {exc.lineno}, column {exc.colno})"
        ) from exc
    return parse_benefits(raw, source=str(file_path))


def dump_benefits(benefits: Iterable[Benefit], *, indent: int = 2) -> str:
    """Serialise benefits back to JSON (handy for scripts and round-trip tests)."""
    payload = {"benefits": [benefit.to_dict() for benefit in benefits]}
    return json.dumps(payload, ensure_ascii=False, indent=indent) + "\n"
