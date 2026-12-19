"""D-Day arithmetic, filtering and Markdown/JSON summaries."""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from typing import Iterable, Sequence

from .models import Benefit

DEFAULT_TITLE = "한국 지원금·혜택 마감 요약"
SOON_DAYS = 30  # "30일 이내 마감"으로 세는 기준
CSV_COLUMNS: tuple[str, ...] = (
    "D-Day",
    "마감일",
    "분야",
    "혜택",
    "대상",
    "주관",
    "공식 안내",
    "id",
)


def _add_years(value: date, years: int) -> date:
    """Move a date by whole years; 29 February falls back to 28 February."""
    try:
        return value.replace(year=value.year + years)
    except ValueError:  # 29 February in a non-leap year
        return value.replace(year=value.year + years, day=28)


def effective_deadline(benefit: Benefit, today: date | None = None) -> date | None:
    """The deadline a user actually faces.

    A yearly benefit whose date already passed rolls forward to the same
    month and day of the next year, which is how annual programmes
    (문화누리카드, 국가건강검진) really behave. Returns ``None`` for "상시".
    """
    if benefit.deadline is None:
        return None
    current = date.today() if today is None else today
    deadline = benefit.deadline
    if benefit.repeat_yearly and deadline < current:
        deadline = _add_years(deadline, current.year - deadline.year)
        if deadline < current:
            deadline = _add_years(benefit.deadline, current.year - benefit.deadline.year + 1)
    return deadline


def days_left(benefit: Benefit, today: date | None = None) -> int | None:
    """Days until the deadline (0 = today), or ``None`` when there is no deadline."""
    current = date.today() if today is None else today
    deadline = effective_deadline(benefit, current)
    if deadline is None:
        return None
    return (deadline - current).days


def is_expired(benefit: Benefit, today: date | None = None) -> bool:
    """True when the deadline is behind us. Ongoing benefits never expire."""
    left = days_left(benefit, today)
    return left is not None and left < 0


def is_ongoing(benefit: Benefit) -> bool:
    return benefit.deadline is None


def format_d_day(days: int | None) -> str:
    """``D-12`` / ``D-Day`` / ``D+3`` / ``상시``."""
    if days is None:
        return "상시"
    if days == 0:
        return "D-Day"
    if days > 0:
        return f"D-{days}"
    return f"D+{abs(days)}"


def _sort_key(benefit: Benefit, today: date) -> tuple[int, int, str]:
    left = days_left(benefit, today)
    # Ongoing benefits (no deadline) go last, then earliest deadline first.
    return (1 if left is None else 0, left if left is not None else 0, benefit.title)


def _search_terms(query: str) -> tuple[str, ...]:
    return tuple(term.casefold() for term in query.split() if term)


def matches_search(benefit: Benefit, query: str) -> bool:
    """True when every word of ``query`` appears somewhere in the benefit.

    The words are matched against the title, category, eligibility summary,
    source organisation and id, case-insensitively. Several words narrow the
    result (they are ANDed), and an empty query matches everything.
    """
    terms = _search_terms(query)
    if not terms:
        return True
    haystack = " ".join(
        (
            benefit.title,
            benefit.category,
            benefit.eligibility,
            benefit.source_org,
            benefit.id,
        )
    ).casefold()
    return all(term in haystack for term in terms)


def filter_benefits(
    benefits: Iterable[Benefit],
    *,
    within_days: int | None = None,
    category: str | None = None,
    search: str | None = None,
    today: date | None = None,
    include_expired: bool = False,
) -> list[Benefit]:
    """Keep the benefits worth acting on, soonest deadline first.

    ``within_days`` keeps only deadlines that fall between today and that many
    days ahead (ongoing benefits have no D-Day and are dropped when it is set).
    It is a window from today on: a deadline that already passed is outside it,
    so ``include_expired`` only widens a window-less selection.
    ``category`` is matched case-insensitively; a comma-separated list keeps any
    of the named categories. ``search`` keeps entries containing every word of
    the query (see :func:`matches_search`).
    """
    current = date.today() if today is None else today
    if within_days is not None and within_days < 0:
        raise ValueError("within_days must be 0 or greater")

    wanted: set[str] | None = None
    if category:
        wanted = {part.strip().casefold() for part in category.split(",") if part.strip()}
        if not wanted:
            wanted = None

    selected: list[Benefit] = []
    for benefit in benefits:
        left = days_left(benefit, current)
        if wanted is not None and benefit.category.casefold() not in wanted:
            continue
        if search and not matches_search(benefit, search):
            continue
        if within_days is not None:
            # 오늘부터 N일째까지의 창. 이미 지난 마감은 창 밖이므로
            # include_expired와 함께 써도 들어오지 않습니다.
            if left is None or not 0 <= left <= within_days:
                continue
        elif not include_expired and left is not None and left < 0:
            continue
        selected.append(benefit)

    return sorted(selected, key=lambda benefit: _sort_key(benefit, current))


def group_by_category(
    benefits: Iterable[Benefit], today: date | None = None
) -> dict[str, list[Benefit]]:
    """Group benefits by category, each group sorted by deadline."""
    current = date.today() if today is None else today
    groups: dict[str, list[Benefit]] = {}
    for benefit in benefits:
        groups.setdefault(benefit.category, []).append(benefit)
    return {
        name: sorted(items, key=lambda benefit: _sort_key(benefit, current))
        for name, items in sorted(groups.items())
    }


def _cell(value: str) -> str:
    """Make a value safe inside a Markdown table cell."""
    return " ".join(value.replace("|", "\\|").split())


def _link(benefit: Benefit) -> str:
    label = benefit.source_org or "공식 안내"
    if not benefit.official_url:
        return _cell(label)
    return f"[{_cell(label)}]({benefit.official_url})"


def _scope_text(
    within_days: int | None, search: str | None, include_expired: bool
) -> str:
    """One line describing the selection the table shows."""
    scope = f"{within_days}일 이내 마감" if within_days is not None else "전체"
    if within_days is None and include_expired:
        scope += " (지난 마감 포함)"
    if search and search.strip():
        scope += f' · 검색어 "{search.strip()}"'
    return scope


def render_markdown(
    benefits: Sequence[Benefit],
    *,
    today: date | None = None,
    within_days: int | None = None,
    title: str = DEFAULT_TITLE,
    search: str | None = None,
    include_expired: bool = False,
) -> str:
    """Render a summary table with D-Day, category, eligibility and official link.

    ``search`` and ``include_expired`` only describe the selection in the header
    line; filtering itself happens in :func:`filter_benefits`.
    """
    current = date.today() if today is None else today
    ordered = sorted(benefits, key=lambda benefit: _sort_key(benefit, current))

    lines = [f"# {title}", ""]
    lines.append(
        f"기준일: {current.isoformat()} · 범위: "
        f"{_scope_text(within_days, search, include_expired)}"
    )
    lines.append("")

    if not ordered:
        lines.append("조건에 맞는 항목이 없습니다.")
        lines.append("")
        return "\n".join(lines)

    lines.append("| D-Day | 마감일 | 분야 | 혜택 | 대상 | 안내 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for benefit in ordered:
        left = days_left(benefit, current)
        deadline = effective_deadline(benefit, current)
        lines.append(
            "| {dday} | {deadline} | {category} | {title} | {eligibility} | {link} |".format(
                dday=format_d_day(left),
                deadline=deadline.isoformat() if deadline is not None else "-",
                category=_cell(benefit.category),
                title=_cell(benefit.title),
                eligibility=_cell(benefit.eligibility) or "-",
                link=_link(benefit),
            )
        )
    lines.append("")

    ongoing = sum(1 for benefit in ordered if benefit.deadline is None)
    soon = sum(
        1
        for benefit in ordered
        if (left := days_left(benefit, current)) is not None and 0 <= left <= SOON_DAYS
    )
    lines.append(
        f"- 총 {len(ordered)}건 · {SOON_DAYS}일 이내 마감 {soon}건 · 상시 {ongoing}건"
    )
    lines.append(
        "- 마감일과 자격은 기관 사정으로 바뀔 수 있으니 신청 전 공식 안내를 확인하세요."
    )
    lines.append("")
    return "\n".join(lines)


def render_json(
    benefits: Sequence[Benefit],
    *,
    today: date | None = None,
    within_days: int | None = None,
    title: str = DEFAULT_TITLE,
    search: str | None = None,
    include_expired: bool = False,
) -> str:
    """Render the same selection as ``render_markdown`` as JSON for scripts.

    Every entry keeps the dataset's own fields (so the output can be fed back
    in with ``--input``) and adds the computed ``effective_deadline``,
    ``days_left`` and ``d_day`` a caller would otherwise have to work out.
    """
    current = date.today() if today is None else today
    ordered = sorted(benefits, key=lambda benefit: _sort_key(benefit, current))

    entries: list[dict[str, object]] = []
    for benefit in ordered:
        left = days_left(benefit, current)
        deadline = effective_deadline(benefit, current)
        entry: dict[str, object] = dict(benefit.to_dict())
        entry["effective_deadline"] = deadline.isoformat() if deadline is not None else None
        entry["days_left"] = left
        entry["d_day"] = format_d_day(left)
        entries.append(entry)

    payload = {
        "title": title,
        "generated_at": current.isoformat(),
        "within_days": within_days,
        "search": search.strip() if search and search.strip() else None,
        "include_expired": include_expired,
        "count": len(entries),
        "benefits": entries,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def render_csv(benefits: Sequence[Benefit], *, today: date | None = None) -> str:
    """Render the selection as an Excel-friendly CSV table.

    The text starts with a UTF-8 BOM so double-clicking the saved file in
    Excel shows Korean instead of mojibake, uses CRLF line endings (RFC 4180),
    and quotes fields that contain commas, quotes or newlines. Ongoing items
    have empty deadline/D-Day cells so spreadsheet formulas can ignore them.
    """
    current = date.today() if today is None else today
    ordered = sorted(benefits, key=lambda benefit: _sort_key(benefit, current))

    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(CSV_COLUMNS)
    for benefit in ordered:
        left = days_left(benefit, current)
        deadline = effective_deadline(benefit, current)
        writer.writerow(
            [
                format_d_day(left),
                deadline.isoformat() if deadline is not None else "",
                benefit.category,
                benefit.title,
                benefit.eligibility,
                benefit.source_org,
                benefit.official_url,
                benefit.id,
            ]
        )
    return "\ufeff" + buffer.getvalue()


def lint_benefits(benefits: Iterable[Benefit]) -> list[dict[str, str]]:
    """Find suspicious entries that a valid dataset can still carry.

    Each finding is ``{"code": ..., "id": ..., "message": ...}``. These do not
    stop the tool from working, so ``check`` reports them as warnings:

    * ``missing-official-url`` — the list has no link to the official notice.
    * ``repeat-yearly-without-deadline`` — ``repeat_yearly`` is true but the
      benefit has no deadline for it to repeat.
    * ``duplicate-title`` — the same title appears more than once.
    """
    entries = list(benefits)
    warnings: list[dict[str, str]] = []
    for benefit in entries:
        if not benefit.official_url:
            warnings.append(
                {
                    "code": "missing-official-url",
                    "id": benefit.id,
                    "message": f"{benefit.id}: 공식 안내 주소(official_url)가 비어 있습니다",
                }
            )
        if benefit.repeat_yearly and benefit.deadline is None:
            warnings.append(
                {
                    "code": "repeat-yearly-without-deadline",
                    "id": benefit.id,
                    "message": (
                        f"{benefit.id}: repeat_yearly가 true인데 deadline이 없어 반복이 쓰이지 않습니다"
                    ),
                }
            )

    by_title: dict[str, list[Benefit]] = {}
    for benefit in entries:
        key = " ".join(benefit.title.split()).casefold()
        by_title.setdefault(key, []).append(benefit)
    for group in by_title.values():
        if len(group) < 2:
            continue
        ids = ", ".join(benefit.id for benefit in group)
        warnings.append(
            {
                "code": "duplicate-title",
                "id": ids,
                "message": f"제목이 같은 항목이 {len(group)}건 있습니다: {group[0].title} ({ids})",
            }
        )
    return warnings
