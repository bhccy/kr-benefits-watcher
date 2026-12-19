from __future__ import annotations

import csv
import io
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


# ------------------------------------------------------------------- search
def search_fixture() -> list[Benefit]:
    return [
        make(
            id="youth-culture-pass",
            title="청년문화예술패스 추가발급 신청",
            category="문화",
            deadline=date(2026, 12, 10),
            eligibility="2006~2007년생(19~20세) 중 미발급자",
            source_org="한국문화예술위원회",
        ),
        make(
            id="energy-voucher",
            title="에너지바우처 신규 신청",
            category="복지",
            deadline=date(2026, 12, 31),
            eligibility="에너지취약계층 세대",
            source_org="한국에너지공단",
        ),
        make(id="k-pass", title="K-패스 대중교통 환급", category="교통"),
    ]


def test_matches_search_finds_a_word_in_the_title():
    benefit = search_fixture()[0]
    assert tracker.matches_search(benefit, "청년") is True


def test_matches_search_looks_at_eligibility_and_source_org():
    benefit = search_fixture()[0]
    assert tracker.matches_search(benefit, "미발급자") is True
    assert tracker.matches_search(benefit, "한국문화예술위원회") is True


def test_matches_search_looks_at_category_and_id():
    benefit = search_fixture()[2]
    assert tracker.matches_search(benefit, "교통") is True
    assert tracker.matches_search(benefit, "k-pass") is True


def test_matches_search_requires_every_word():
    benefit = search_fixture()[1]
    assert tracker.matches_search(benefit, "에너지 신청") is True
    assert tracker.matches_search(benefit, "에너지 청년") is False


def test_matches_search_ignores_case_and_extra_spaces():
    benefit = search_fixture()[2]
    assert tracker.matches_search(benefit, "  K-PASS  ") is True


def test_matches_search_with_an_empty_query_matches_everything():
    benefit = search_fixture()[2]
    assert tracker.matches_search(benefit, "") is True
    assert tracker.matches_search(benefit, "   ") is True


def test_filter_applies_search_alongside_the_other_filters():
    items = search_fixture()
    kept = tracker.filter_benefits(items, search="청년", today=TODAY)
    assert [item.id for item in kept] == ["youth-culture-pass"]

    kept = tracker.filter_benefits(items, search="신청", category="복지", today=TODAY)
    assert [item.id for item in kept] == ["energy-voucher"]

    kept = tracker.filter_benefits(items, search="청년", within_days=1, today=TODAY)
    assert kept == []


def test_filter_with_an_unknown_search_word_keeps_nothing():
    assert tracker.filter_benefits(search_fixture(), search="없는말", today=TODAY) == []


def test_render_markdown_records_the_search_word():
    text = tracker.render_markdown(
        search_fixture()[:1], today=TODAY, search=" 청년 "
    )
    assert '범위: 전체 · 검색어 "청년"' in text


def test_render_markdown_marks_expired_inclusion():
    text = tracker.render_markdown([], today=TODAY, include_expired=True)
    assert "범위: 전체 (지난 마감 포함)" in text


def test_render_markdown_keeps_the_scope_plain_without_flags():
    text = tracker.render_markdown([], today=TODAY)
    assert "범위: 전체\n" in text


def test_render_json_records_the_search_word():
    payload = json.loads(tracker.render_json(search_fixture()[:1], today=TODAY, search="청년"))
    assert payload["search"] == "청년"


def test_render_json_has_null_search_without_a_query():
    payload = json.loads(tracker.render_json(search_fixture()[:1], today=TODAY))
    assert payload["search"] is None


def test_render_json_records_expired_inclusion():
    without = json.loads(tracker.render_json(search_fixture(), today=TODAY))
    assert without["include_expired"] is False
    with_flag = json.loads(
        tracker.render_json(search_fixture(), today=TODAY, include_expired=True)
    )
    assert with_flag["include_expired"] is True


# --------------------------------------------------------------------- CSV (0.4.0)
def read_csv(text: str) -> list[list[str]]:
    assert text.startswith("\ufeff")
    return list(csv.reader(io.StringIO(text[1:])))


def test_render_csv_has_header_and_rows_in_d_day_order():
    items = [
        make(id="always", title="K-패스", category="교통"),
        make(
            id="pass",
            title="청년문화예술패스",
            category="문화",
            deadline=date(2026, 12, 10),
            eligibility="19~20세",
            official_url="https://youthculturepass.or.kr",
            source_org="한국문화예술위원회",
        ),
    ]
    text = tracker.render_csv(items, today=TODAY)
    assert text.startswith("\ufeff")
    assert text.endswith("\r\n")
    rows = read_csv(text)
    assert rows[0] == list(tracker.CSV_COLUMNS)
    assert rows[1] == [
        "D-4",
        "2026-12-10",
        "문화",
        "청년문화예술패스",
        "19~20세",
        "한국문화예술위원회",
        "https://youthculturepass.or.kr",
        "pass",
    ]
    assert rows[2] == ["상시", "", "교통", "K-패스", "", "", "", "always"]


def test_render_csv_rolls_yearly_deadline_forward():
    items = [make(id="nuri", deadline=date(2025, 12, 31), repeat_yearly=True)]
    rows = read_csv(tracker.render_csv(items, today=TODAY))
    assert rows[1][0] == "D-25"
    assert rows[1][1] == "2026-12-31"


def test_render_csv_quotes_commas_quotes_and_newlines():
    items = [make(title='가,"나"\n다', eligibility="첫 줄, 둘째 줄")]
    rows = read_csv(tracker.render_csv(items, today=TODAY))
    assert rows[1][3] == '가,"나"\n다'
    assert rows[1][4] == "첫 줄, 둘째 줄"


def test_render_csv_with_no_items_is_just_the_header():
    text = tracker.render_csv([], today=TODAY)
    assert text == "\ufeff" + ",".join(tracker.CSV_COLUMNS) + "\r\n"


# ---------------------------------------------------------------- lint_benefits

def test_lint_benefits_is_quiet_for_a_complete_dataset():
    items = [
        make(
            id="a",
            official_url="https://a.kr",
            deadline=date(2026, 12, 31),
            repeat_yearly=True,
        )
    ]
    assert tracker.lint_benefits(items) == []


def test_lint_benefits_warns_missing_official_url():
    [warning] = tracker.lint_benefits([make(id="a")])
    assert warning["code"] == "missing-official-url"
    assert warning["id"] == "a"
    assert "official_url" in warning["message"]


def test_lint_benefits_warns_repeat_yearly_without_deadline():
    [warning] = tracker.lint_benefits(
        [make(id="a", official_url="https://a.kr", repeat_yearly=True)]
    )
    assert warning["code"] == "repeat-yearly-without-deadline"
    assert "repeat_yearly" in warning["message"]


def test_lint_benefits_warns_duplicate_titles_ignoring_case_and_spaces():
    items = [
        make(id="a", title="문화 누리카드", official_url="https://a.kr"),
        make(id="b", title=" 문화  누리카드 ", official_url="https://b.kr"),
    ]
    [warning] = tracker.lint_benefits(items)
    assert warning["code"] == "duplicate-title"
    assert warning["id"] == "a, b"
    assert "2건" in warning["message"]
