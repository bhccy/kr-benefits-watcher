"""Command-line interface: ``kr-benefits {list,export-ics,check}``."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from importlib.resources import files
from pathlib import Path
from typing import Sequence

from . import __version__
from .ics import DEFAULT_CALENDAR_NAME, count_events, write_calendar
from .models import Benefit, BenefitDataError, load_benefits, parse_benefits
from .tracker import (
    SOON_DAYS,
    days_left,
    effective_deadline,
    filter_benefits,
    format_d_day,
    is_expired,
    render_json,
    render_markdown,
)

DEFAULT_DATA_FILE = "kr_benefits_2026_12.json"
PROGRAM = "kr-benefits"

FORMATS = {"markdown": "markdown", "md": "markdown", "json": "json"}


def _iso_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(
            f"날짜는 YYYY-MM-DD 형식이어야 합니다: {value!r}"
        ) from exc


def _non_negative_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"정수가 아닙니다: {value!r}") from exc
    if number < 0:
        raise argparse.ArgumentTypeError("0 이상의 정수를 입력하세요")
    return number


def _output_format(value: str) -> str:
    key = value.strip().lower()
    if key not in FORMATS:
        choices = ", ".join(sorted(FORMATS))
        raise argparse.ArgumentTypeError(f"출력 형식은 {choices} 중 하나입니다: {value!r}")
    return FORMATS[key]


def bundled_benefits() -> list[Benefit]:
    """Load the example dataset shipped inside the package."""
    resource = files("kr_benefits_watcher").joinpath("data", DEFAULT_DATA_FILE)
    text = resource.read_text(encoding="utf-8")
    return parse_benefits(json.loads(text), source=f"package:{DEFAULT_DATA_FILE}")


def _load(input_path: str | None) -> list[Benefit]:
    if input_path:
        return load_benefits(input_path)
    return bundled_benefits()


def _add_filter_args(parser: argparse.ArgumentParser) -> None:
    """The scope flags shared by ``list`` and ``export-ics``."""
    parser.add_argument(
        "--within-days",
        type=_non_negative_int,
        metavar="N",
        help="N일 이내에 마감하는 항목만 (예: 14)",
    )
    parser.add_argument(
        "--category",
        metavar="분야",
        help="분야로 거르기 (쉼표로 여러 개, 예: 문화,복지)",
    )
    parser.add_argument(
        "--today",
        type=_iso_date,
        metavar="YYYY-MM-DD",
        help="D-Day 계산 기준일 (기본: 오늘)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM,
        description=(
            "한국 정부 지원금·혜택의 마감일을 D-Day로 보여 주고, "
            "캘린더(.ics)·JSON·Markdown으로 내보내는 도구입니다."
        ),
        epilog=(
            "예: kr-benefits list --within-days 14 / "
            "kr-benefits list --format json -o deadlines.json / "
            "kr-benefits export-ics data.json -o deadlines.ics --within-days 30"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{PROGRAM} {__version__}",
        help="버전을 보여 줍니다",
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="명령")

    list_parser = subparsers.add_parser(
        "list", help="마감이 가까운 혜택을 Markdown 표나 JSON으로 보여 줍니다"
    )
    list_parser.add_argument(
        "--input",
        metavar="JSON",
        help=f"데이터 파일 경로 (기본: 내장 예시 데이터 {DEFAULT_DATA_FILE})",
    )
    _add_filter_args(list_parser)
    list_parser.add_argument(
        "--format",
        type=_output_format,
        default="markdown",
        metavar="형식",
        help="출력 형식: markdown 또는 json (기본: markdown)",
    )
    list_parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="화면 대신 파일로 저장합니다 (예: deadlines.json)",
    )

    export_parser = subparsers.add_parser(
        "export-ics", help="마감일을 .ics 캘린더 파일로 내보냅니다"
    )
    export_parser.add_argument("input", metavar="JSON", help="데이터 파일 경로")
    export_parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        default="deadlines.ics",
        help="저장할 .ics 파일 (기본: deadlines.ics)",
    )
    export_parser.add_argument(
        "--calendar-name",
        default=DEFAULT_CALENDAR_NAME,
        help="캘린더 이름 (기본: %(default)s)",
    )
    _add_filter_args(export_parser)
    export_parser.add_argument(
        "--include-expired",
        action="store_true",
        help="이미 지난 일회성 마감도 함께 넣습니다",
    )

    check_parser = subparsers.add_parser(
        "check", help="데이터 파일이 올바른지 검사하고 요약을 보여 줍니다"
    )
    check_parser.add_argument("input", metavar="JSON", help="데이터 파일 경로")
    check_parser.add_argument(
        "--today",
        type=_iso_date,
        metavar="YYYY-MM-DD",
        help="만료 판정 기준일 (기본: 오늘)",
    )

    return parser


def _emit(text: str, output: str | None) -> int:
    """Print ``text`` or write it to ``output``, reporting where it went."""
    if not text.endswith("\n"):
        text += "\n"
    if not output:
        print(text, end="")
        return 0
    target = Path(output)
    if str(target.parent) not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"저장했습니다: {target}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    benefits = _load(args.input)
    today = args.today or date.today()
    selected = filter_benefits(
        benefits,
        within_days=args.within_days,
        category=args.category,
        today=today,
    )
    if args.format == "json":
        text = render_json(selected, today=today, within_days=args.within_days)
    else:
        text = render_markdown(selected, today=today, within_days=args.within_days)
    return _emit(text, args.output)


def _cmd_export_ics(args: argparse.Namespace) -> int:
    benefits = _load(args.input)
    today = args.today or date.today()
    selected = filter_benefits(
        benefits,
        within_days=args.within_days,
        category=args.category,
        today=today,
        include_expired=args.include_expired,
    )
    target = write_calendar(
        args.output,
        selected,
        calendar_name=args.calendar_name,
        today=today,
        include_expired=args.include_expired,
    )
    events = count_events(selected, today=today, include_expired=args.include_expired)
    print(f"{events}개 마감일을 {target}에 저장했습니다.")
    print("구글 캘린더 → 설정 → 가져오기, 또는 파일을 열어 캘린더에 추가하세요.")
    return 0


def _deadline_label(benefit: Benefit, today: date) -> str:
    """마감일 표기. 매년 반복은 올해로 넘긴 실제 적용일을 쓰고 그 사실을 덧붙입니다."""
    deadline = effective_deadline(benefit, today)
    text = deadline.isoformat() if deadline is not None else "-"
    if benefit.repeat_yearly:
        text += ", 매년 반복"
    return text


def _cmd_check(args: argparse.Namespace) -> int:
    benefits = _load(args.input)
    today = args.today or date.today()

    ongoing = [benefit for benefit in benefits if benefit.deadline is None]
    expired = [benefit for benefit in benefits if is_expired(benefit, today)]
    upcoming = [
        benefit
        for benefit in benefits
        if benefit.deadline is not None and not is_expired(benefit, today)
    ]
    soon = [
        benefit
        for benefit in upcoming
        if (left := days_left(benefit, today)) is not None and left <= SOON_DAYS
    ]
    soon.sort(key=lambda benefit: (days_left(benefit, today), benefit.title))

    print(f"OK  {args.input}")
    print(
        f"  전체 {len(benefits)}건 · 다가오는 마감 {len(upcoming)}건"
        f" ({SOON_DAYS}일 이내 {len(soon)}건) · 상시 {len(ongoing)}건"
    )
    if expired:
        print(
            f"  마감 지남 {len(expired)}건: "
            + ", ".join(
                f"{benefit.id} ({_deadline_label(benefit, today)})"
                for benefit in expired
            )
        )
    categories = sorted({benefit.category for benefit in benefits})
    print("  분야: " + ", ".join(categories))
    for benefit in soon:
        print(
            f"  - {format_d_day(days_left(benefit, today))} {benefit.title}"
            f" ({_deadline_label(benefit, today)})"
        )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return _cmd_list(args)
        if args.command == "export-ics":
            return _cmd_export_ics(args)
        if args.command == "check":
            return _cmd_check(args)
    except BenefitDataError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 1
    parser.error(f"알 수 없는 명령: {args.command}")
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
