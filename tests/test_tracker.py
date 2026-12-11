from __future__ import annotations

import json
from datetime import date

import pytest

from kr_benefits_watcher import tracker
from kr_benefits_watcher.models import Benefit

TODAY = date(2026, 12, 6)


def make(**overrides) -> Benefit:
    data = {"id": "sample", "title": "예시 혜택", "category": "문화"}
    data.update(overrides)
    return Benefit(**data)


def test_days_left_counts_days_until_deadline():
    assert tracker.days_left(make(deadline=date(2026, 12, 31)), TODAY) == 25


def test_days_left_on_deadline_day_is_zero():
    assert tracker.days_left(make(deadline=TODAY), TODAY) == 0


def test_days_left_is_negative_after_deadline():
    assert tracker.days_left(make(deadline=date(2026, 12, 1)), TODAY) == -5


def test_days_left_is_none_without_deadline():
    assert tracker.days_left(make(), TODAY) is None


def test_is_expired_for_past_deadline():
    assert tracker.is_expired(make(deadline=date(2026, 12, 5)), TODAY) is True


def test_is_not_expired_on_deadline_day():
    assert tracker.is_expired(make(deadline=TODAY), TODAY) is False


def test_ongoing_benefit_never_expires():
    assert tracker.is_expired(make(), TODAY) is False


def test_yearly_benefit_rolls_forward_to_next_occurrence():
    benefit = make(deadline=date(2025, 12, 31), repeat_yearly=True)
    assert tracker.effective_deadline(benefit, TODAY) == date(2026, 12, 31)
    assert tracker.days_left(benefit, TODAY) == 25
    assert tracker.is_expired(benefit, TODAY) is False


def test_yearly_benefit_keeps_deadline_still_ahead_this_year():
    benefit = make(deadline=date(2026, 12, 31), repeat_yearly=True)
    assert tracker.effective_deadline(benefit, TODAY) == date(2026, 12, 31)


def test_yearly_benefit_handles_leap_day():
    benefit = make(deadline=date(2024, 2, 29), repeat_yearly=True)
    assert tracker.effective_deadline(benefit, date(2026, 3, 1)) == date(2027, 2, 28)


def test_yearly_benefit_moves_from_leap_day_to_this_year():
    benefit = make(deadline=date(2024, 2, 29), repeat_yearly=True)
    assert tracker.effective_deadline(benefit, date(2026, 1, 10)) == date(2026, 2, 28)


def test_filter_drops_expired_items():
    items = [
        make(id="old", deadline=date(2026, 11, 30)),
        make(id="new", deadline=date(2026, 12, 20)),
    ]
    kept = tracker.filter_benefits(items, today=TODAY)
    assert [item.id for item in kept] == ["new"]


def test_filter_can_include_expired_items():
    items = [make(id="old", deadline=date(2026, 11, 30))]
    kept = tracker.filter_benefits(items, today=TODAY, include_expired=True)
    assert [item.id for item in kept] == ["old"]


def test_filter_within_days_includes_boundaries():
    items = [
        make(id="today", deadline=TODAY),
        make(id="edge", deadline=date(2026, 12, 20)),
        make(id="later", deadline=date(2026, 12, 21)),
    ]
    kept = tracker.filter_benefits(items, within_days=14, today=TODAY)
    assert [item.id for item in kept] == ["today", "edge"]


def test_filter_within_days_drops_ongoing_items():
    items = [make(id="always")]
    assert tracker.filter_benefits(items, within_days=30, today=TODAY) == []


def test_filter_within_days_is_a_window_from_today():
    items = [
        make(id="today", deadline=TODAY),
        make(id="tomorrow", deadline=date(2026, 12, 7)),
        make(id="yesterday", deadline=date(2026, 12, 5)),
    ]
    kept = tracker.filter_benefits(items, within_days=0, today=TODAY)
    assert [item.id for item in kept] == ["today"]


def test_filter_within_days_keeps_window_outside_expired_items():
    # 창은 오늘부터 N일째까지이므로, include_expired를 켜도 지난 마감은 들어오지 않습니다.
    items = [
        make(id="old", deadline=date(2025, 1, 31)),
        make(id="soon", deadline=date(2026, 12, 8)),
    ]
    kept = tracker.filter_benefits(items, within_days=5, today=TODAY, include_expired=True)
    assert [item.id for item in kept] == ["soon"]


def test_filter_include_expired_without_window_keeps_everything():
    items = [
        make(id="old", deadline=date(2025, 1, 31)),
        make(id="soon", deadline=date(2026, 12, 8)),
        make(id="always"),
    ]
    kept = tracker.filter_benefits(items, today=TODAY, include_expired=True)
    assert [item.id for item in kept] == ["old", "soon", "always"]


def test_filter_without_within_days_keeps_ongoing_items_last():
    items = [
        make(id="always"),
        make(id="soon", deadline=date(2026, 12, 10)),
    ]
    kept = tracker.filter_benefits(items, today=TODAY)
    assert [item.id for item in kept] == ["soon", "always"]


def test_filter_sorts_by_deadline_then_title():
    items = [
        make(id="b", title="나", deadline=date(2026, 12, 10)),
        make(id="a", title="가", deadline=date(2026, 12, 10)),
        make(id="c", title="다", deadline=date(2026, 12, 9)),
    ]
    kept = tracker.filter_benefits(items, today=TODAY)
    assert [item.id for item in kept] == ["c", "a", "b"]


def test_filter_by_category_is_case_insensitive():
    items = [
        make(id="culture", category="문화"),
        make(id="money", category="금융"),
    ]
    kept = tracker.filter_benefits(items, category="금융", today=TODAY)
    assert [item.id for item in kept] == ["money"]


def test_filter_by_several_categories():
    items = [
        make(id="culture", category="문화"),
        make(id="money", category="금융"),
        make(id="health", category="건강"),
    ]
    kept = tracker.filter_benefits(items, category="문화, 건강", today=TODAY)
    assert [item.id for item in kept] == ["culture", "health"]


def test_filter_rejects_negative_within_days():
    with pytest.raises(ValueError):
        tracker.filter_benefits([], within_days=-1, today=TODAY)


def test_group_by_category_sorts_groups_and_members():
    items = [
        make(id="b2", category="복지", deadline=date(2026, 12, 20)),
        make(id="b1", category="복지", deadline=date(2026, 12, 10)),
        make(id="a1", category="건강", deadline=date(2026, 12, 31)),
    ]
    groups = tracker.group_by_category(items, today=TODAY)
    assert list(groups) == ["건강", "복지"]
    assert [item.id for item in groups["복지"]] == ["b1", "b2"]


def test_format_d_day():
    assert tracker.format_d_day(0) == "D-Day"
    assert tracker.format_d_day(12) == "D-12"
    assert tracker.format_d_day(-3) == "D+3"
    assert tracker.format_d_day(None) == "상시"


def test_render_markdown_has_table_rows():
    items = [
        make(
            id="pass",
            title="청년문화예술패스 추가발급 신청",
            category="문화",
            deadline=date(2026, 12, 10),
            eligibility="19~20세",
            official_url="https://youthculturepass.or.kr",
            source_org="한국문화예술위원회",
        ),
        make(id="always", title="K-패스", category="교통"),
    ]
    text = tracker.render_markdown(items, today=TODAY, within_days=None)
    assert "기준일: 2026-12-06" in text
    assert "| D-4 | 2026-12-10 | 문화 |" in text
    assert "[한국문화예술위원회](https://youthculturepass.or.kr)" in text
    assert "| 상시 | - | 교통 |" in text
    assert "총 2건 · 30일 이내 마감 1건 · 상시 1건" in text


def test_render_markdown_within_days_title():
    text = tracker.render_markdown([], today=TODAY, within_days=7)
    assert "범위: 7일 이내 마감" in text
    assert "조건에 맞는 항목이 없습니다." in text


def test_render_markdown_escapes_pipes_and_newlines():
    items = [make(title="가|나", eligibility="첫 줄\n둘째 줄")]
    text = tracker.render_markdown(items, today=TODAY)
    assert "가\\|나" in text
    assert "첫 줄 둘째 줄" in text


def test_render_json_rolls_yearly_deadline_forward():
    items = [make(id="nuri", deadline=date(2025, 12, 31), repeat_yearly=True)]
    payload = json.loads(tracker.render_json(items, today=TODAY))
    entry = payload["benefits"][0]
    assert entry["deadline"] == "2025-12-31"
    assert entry["effective_deadline"] == "2026-12-31"
    assert entry["days_left"] == 25
    assert entry["d_day"] == "D-25"


def test_render_json_records_scope_and_count():
    items = [make(id="a", deadline=date(2026, 12, 10)), make(id="b")]
    payload = json.loads(tracker.render_json(items, today=TODAY, within_days=7))
    assert payload["within_days"] == 7
    assert payload["count"] == 2
    assert payload["generated_at"] == "2026-12-06"
    assert [entry["id"] for entry in payload["benefits"]] == ["a", "b"]
