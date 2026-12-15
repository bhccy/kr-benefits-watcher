from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from kr_benefits_watcher import ics
from kr_benefits_watcher.models import Benefit

TODAY = date(2026, 12, 6)
NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=timezone.utc)


def make(**overrides) -> Benefit:
    data = {"id": "sample", "title": "예시 혜택", "category": "문화"}
    data.update(overrides)
    return Benefit(**data)


def build(*benefits: Benefit, **kwargs) -> str:
    return ics.build_calendar(list(benefits), today=TODAY, now=NOW, **kwargs)


def unfold(content: str) -> str:
    return content.replace("\r\n ", "")


def event_blocks(content: str) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] | None = None
    for line in content.split("\r\n"):
        if line == "BEGIN:VEVENT":
            current = []
        elif line == "END:VEVENT" and current is not None:
            blocks.append(current)
            current = None
        elif current is not None:
            current.append(line)
    return blocks


def test_calendar_envelope():
    content = build(make(deadline=date(2026, 12, 31)))
    assert content.startswith("BEGIN:VCALENDAR\r\n")
    assert content.endswith("END:VCALENDAR\r\n")
    assert "VERSION:2.0\r\n" in content
    assert "PRODID:" in content
    assert "CALSCALE:GREGORIAN\r\n" in content


def test_line_endings_are_crlf_only():
    content = build(make(deadline=date(2026, 12, 31)))
    assert content.count("\n") == content.count("\r\n")


def test_event_uses_all_day_dates():
    content = build(make(id="nuri", title="문화누리카드", deadline=date(2026, 12, 31)))
    assert "UID:nuri-20261231@kr-benefits-watcher" in content
    assert "DTSTAMP:20261206T120000Z" in content
    assert "DTSTART;VALUE=DATE:20261231" in content
    assert "DTEND;VALUE=DATE:20270101" in content
    assert "SUMMARY:문화누리카드 마감" in content


def test_event_carries_url_and_description():
    benefit = make(
        id="checkup",
        title="국가건강검진",
        category="건강",
        deadline=date(2026, 12, 31),
        eligibility="만 20세 이상 짝수년도 출생자",
        official_url="https://www.nhis.or.kr/",
        source_org="국민건강보험공단",
    )
    content = build(benefit)
    unfolded = unfold(content)
    assert "URL:https://www.nhis.or.kr/" in content
    assert "CATEGORIES:건강" in content
    assert (
        "DESCRIPTION:대상: 만 20세 이상 짝수년도 출생자 / 주관: 국민건강보험공단"
        in unfolded
    )


def test_yearly_benefit_gets_yearly_rule():
    content = build(make(deadline=date(2026, 12, 31), repeat_yearly=True))
    assert "RRULE:FREQ=YEARLY" in content


def test_one_time_benefit_has_no_rule():
    content = build(make(deadline=date(2026, 12, 31)))
    assert "RRULE" not in content


def test_ongoing_benefit_is_skipped():
    content = build(make(id="k-pass"))
    assert event_blocks(content) == []


def test_one_event_per_dated_benefit_sorted_by_date():
    content = build(
        make(id="late", title="나중", deadline=date(2026, 12, 31)),
        make(id="early", title="먼저", deadline=date(2026, 12, 10)),
    )
    blocks = event_blocks(content)
    assert len(blocks) == 2
    assert any(line == "UID:early-20261210@kr-benefits-watcher" for line in blocks[0])
    assert any(line == "UID:late-20261231@kr-benefits-watcher" for line in blocks[1])


def test_expired_one_time_benefit_is_skipped():
    content = build(make(deadline=date(2026, 1, 31)))
    assert event_blocks(content) == []


def test_expired_one_time_benefit_can_be_included():
    content = build(make(deadline=date(2026, 1, 31)), include_expired=True)
    assert len(event_blocks(content)) == 1


def test_uids_are_unique():
    content = build(
        make(id="a", deadline=date(2026, 12, 10)),
        make(id="b", deadline=date(2026, 12, 10)),
        make(id="c", deadline=date(2026, 12, 31)),
    )
    uids = [line for line in content.split("\r\n") if line.startswith("UID:")]
    assert len(uids) == len(set(uids)) == 3


def test_escape_text_escapes_special_characters():
    bs = chr(92)
    raw = "세미콜론;쉼표,역슬래시" + bs
    expected = "세미콜론" + bs + ";쉼표" + bs + ",역슬래시" + bs * 2
    assert ics.escape_text(raw) == expected


def test_escape_text_turns_newlines_into_literal_escape():
    bs = chr(92)
    assert ics.escape_text("첫 줄\n둘째 줄") == "첫 줄" + bs + "n둘째 줄"


def test_escape_text_leaves_plain_text_alone():
    assert ics.escape_text("보통 문장") == "보통 문장"


def test_long_lines_are_folded_at_75_octets():
    long_title = "아주 긴 이름의 지원금 " * 8
    content = build(make(title=long_title, deadline=date(2026, 12, 31)))
    physical = content.split("\r\n")
    assert all(len(line.encode("utf-8")) <= 75 for line in physical)
    assert f"SUMMARY:{long_title} 마감" in unfold(content)


def test_folding_does_not_split_a_multibyte_character():
    content = build(make(title="가" * 60, deadline=date(2026, 12, 31)))
    assert "가" * 60 in unfold(content)
    for line in content.split("\r\n"):
        line.encode("utf-8").decode("utf-8")  # would raise on a split character


def test_fold_line_keeps_short_line():
    assert ics.fold_line("SUMMARY:짧음") == "SUMMARY:짧음"


def test_write_calendar_creates_utf8_file(tmp_path):
    target = tmp_path / "nested" / "deadlines.ics"
    path = ics.write_calendar(
        target, [make(deadline=date(2026, 12, 31))], today=TODAY, now=NOW
    )
    assert path == target
    assert path.read_bytes().decode("utf-8").startswith("BEGIN:VCALENDAR")


def test_count_events_counts_only_dated_items():
    benefits = [
        make(id="a", deadline=date(2026, 12, 31)),
        make(id="b"),
    ]
    assert ics.count_events(benefits, today=TODAY) == 1


def test_calendar_name_is_escaped():
    content = build(make(deadline=date(2026, 12, 31)), calendar_name="지원금, 마감")
    assert "X-WR-CALNAME:지원금\\, 마감" in content


# ---------------------------------------------------------------- reminders
def test_no_alarm_is_written_by_default():
    content = build(make(deadline=date(2026, 12, 31)))
    assert "VALARM" not in content


def test_reminder_adds_a_display_alarm():
    content = build(make(title="문화누리카드", deadline=date(2026, 12, 31)), remind_days=[3])
    assert content.count("BEGIN:VALARM") == 1
    assert "ACTION:DISPLAY" in content
    assert "DESCRIPTION:문화누리카드 마감" in content
    assert "TRIGGER:-P3D" in content
    assert content.count("END:VALARM") == 1


def test_several_reminders_are_sorted_and_deduplicated():
    content = build(make(deadline=date(2026, 12, 31)), remind_days=[1, 7, 1, 0])
    triggers = [line for line in content.split("\r\n") if line.startswith("TRIGGER:")]
    assert triggers == ["TRIGGER:-P7D", "TRIGGER:-P1D", "TRIGGER:-P0D"]


def test_alarm_stays_inside_its_event():
    content = build(make(deadline=date(2026, 12, 31)), remind_days=[2])
    block = event_blocks(content)[0]
    assert block.count("BEGIN:VALARM") == 1
    assert "TRIGGER:-P2D" in block
    assert block.count("END:VALARM") == 1


def test_each_event_gets_its_own_alarm():
    content = build(
        make(id="a", deadline=date(2026, 12, 10)),
        make(id="b", deadline=date(2026, 12, 31)),
        remind_days=[1],
    )
    assert content.count("BEGIN:VALARM") == 2
    for block in event_blocks(content):
        assert any(line == "TRIGGER:-P1D" for line in block)


def test_alarm_description_is_escaped():
    bs = chr(92)
    content = build(make(title="쉼표, 제목", deadline=date(2026, 12, 31)), remind_days=[1])
    assert "DESCRIPTION:쉼표" + bs + ", 제목 마감" in unfold(content)


def test_reminder_days_reject_negatives():
    with pytest.raises(ValueError):
        build(make(deadline=date(2026, 12, 31)), remind_days=[-1])


def test_reminder_days_reject_non_numbers():
    with pytest.raises(ValueError):
        build(make(deadline=date(2026, 12, 31)), remind_days=["3"])


def test_normalise_remind_days_accepts_none():
    assert ics.normalise_remind_days(None) == []


def test_write_calendar_passes_reminders_through(tmp_path):
    target = tmp_path / "reminded.ics"
    ics.write_calendar(
        target,
        [make(deadline=date(2026, 12, 31))],
        today=TODAY,
        now=NOW,
        remind_days=[7],
    )
    content = target.read_bytes().decode("utf-8")
    assert "TRIGGER:-P7D" in content
