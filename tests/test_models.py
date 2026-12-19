from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from kr_benefits_watcher.models import (
    BENEFIT_FIELDS,
    DERIVED_FIELDS,
    Benefit,
    BenefitDataError,
    dump_benefits,
    load_benefits,
    parse_benefits,
    parse_date,
)


# ------------------------------------------------------------------ date parsing
def test_parse_date_accepts_full_iso_date():
    assert parse_date("2026-12-31") == date(2026, 12, 31)


def test_parse_date_treats_null_and_empty_as_no_deadline():
    assert parse_date(None) is None
    assert parse_date("") is None


def test_parse_date_keeps_a_date_object():
    assert parse_date(date(2026, 12, 31)) == date(2026, 12, 31)


def test_parse_date_drops_the_time_of_a_datetime():
    assert parse_date(datetime(2026, 12, 31, 15, 30)) == date(2026, 12, 31)


def test_parse_date_strips_surrounding_spaces():
    assert parse_date("  2026-12-31 ") == date(2026, 12, 31)


@pytest.mark.parametrize(
    "value",
    [
        "20261231",  # 3.11+ would otherwise read this as a date
        "2026-1-5",
        "26-12-31",
        "2026-12-31T15:00:00",
        "2026/12/31",
        "2026-13-01",
        "2026-02-30",
        "12월 31일",
    ],
)
def test_parse_date_rejects_non_iso_or_impossible_dates(value):
    with pytest.raises(BenefitDataError):
        parse_date(value)


def test_parse_date_names_the_field_it_rejected():
    with pytest.raises(BenefitDataError, match="updated_at"):
        parse_date("20261231", field="updated_at")


# ---------------------------------------------------------------- dataset loading
def write(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


ENTRY = {"id": "nuri", "title": "문화누리카드", "category": "문화", "deadline": "2026-12-31"}


def test_load_benefits_reads_utf8_file(tmp_path):
    path = write(tmp_path / "data.json", [ENTRY])
    [benefit] = load_benefits(path)
    assert benefit.title == "문화누리카드"
    assert benefit.deadline == date(2026, 12, 31)


def test_load_benefits_tolerates_a_utf8_bom(tmp_path):
    path = tmp_path / "bom.json"
    path.write_text("\ufeff" + json.dumps([ENTRY]), encoding="utf-8")
    [benefit] = load_benefits(path)
    assert benefit.id == "nuri"


def test_load_benefits_reports_a_missing_file(tmp_path):
    with pytest.raises(BenefitDataError, match="file not found"):
        load_benefits(tmp_path / "nope.json")


def test_load_benefits_reports_invalid_json_with_position(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(BenefitDataError, match="invalid JSON"):
        load_benefits(path)


def test_load_benefits_rejects_the_lenient_deadline_format(tmp_path):
    path = write(tmp_path / "data.json", [dict(ENTRY, deadline="20261231")])
    with pytest.raises(BenefitDataError, match="deadline"):
        load_benefits(path)


def test_parse_benefits_accepts_a_bare_array():
    [benefit] = parse_benefits([ENTRY])
    assert benefit.id == "nuri"


def test_parse_benefits_accepts_an_object_with_metadata():
    [benefit] = parse_benefits({"notice": "예시", "benefits": [ENTRY]})
    assert benefit.id == "nuri"


def test_parse_benefits_rejects_a_missing_array():
    with pytest.raises(BenefitDataError, match="benefits"):
        parse_benefits({"items": []})


def test_parse_benefits_rejects_duplicate_ids():
    with pytest.raises(BenefitDataError, match="duplicate id"):
        parse_benefits([ENTRY, dict(ENTRY, title="다른 이름")])


def test_parse_benefits_names_the_failing_entry():
    with pytest.raises(BenefitDataError, match="entry #2"):
        parse_benefits([ENTRY, dict(ENTRY, id="second", deadline="2026-12-32")])


def test_repeat_yearly_must_be_a_json_boolean():
    # "true" (a string) would be truthy if it were accepted, hiding a typo.
    with pytest.raises(BenefitDataError, match="repeat_yearly"):
        parse_benefits([dict(ENTRY, repeat_yearly="true")])


def test_repeat_yearly_accepts_zero_and_one():
    [benefit] = parse_benefits([dict(ENTRY, repeat_yearly=1)])
    assert benefit.repeat_yearly is True


@pytest.mark.parametrize("field", ["id", "title", "category"])
def test_required_text_fields_must_not_be_blank(field):
    with pytest.raises(BenefitDataError, match=field):
        parse_benefits([dict(ENTRY, **{field: "  "})])


def test_official_url_must_be_http():
    with pytest.raises(BenefitDataError, match="official_url"):
        parse_benefits([dict(ENTRY, official_url="www.mnuri.kr")])


def test_dump_benefits_round_trips(tmp_path):
    benefits = load_benefits(
        write(
            tmp_path / "data.json",
            [dict(ENTRY, repeat_yearly=True, eligibility="수급자", source_org="한국문화예술위원회")],
        )
    )
    text = dump_benefits(benefits)
    assert json.loads(text)["benefits"][0]["deadline"] == "2026-12-31"
    assert parse_benefits(json.loads(text)) == benefits


def test_benefit_to_dict_keeps_the_dataset_fields():
    benefit = Benefit(id="a", title="가", category="문화", deadline=date(2026, 12, 31))
    assert benefit.to_dict() == {
        "id": "a",
        "title": "가",
        "category": "문화",
        "deadline": "2026-12-31",
        "repeat_yearly": False,
        "eligibility": "",
        "official_url": "",
        "source_org": "",
    }


# ---------------------------------------------------- strict fields (new in 0.4.0)
def test_benefit_fields_match_the_dataclass():
    from dataclasses import fields as dataclass_fields

    assert BENEFIT_FIELDS == tuple(field.name for field in dataclass_fields(Benefit))
    assert set(BENEFIT_FIELDS).isdisjoint(DERIVED_FIELDS)


def test_unknown_field_is_rejected_with_a_typo_suggestion():
    # "deadLine" would otherwise be ignored and silently turn the item into 상시.
    with pytest.raises(BenefitDataError, match="did you mean 'deadline'"):
        parse_benefits([dict(ENTRY, deadLine="2026-12-31")])


def test_unknown_field_reports_which_entry_and_allowed_fields():
    with pytest.raises(BenefitDataError) as excinfo:
        parse_benefits([ENTRY, dict(ENTRY, id="second", notes="메모")])
    message = str(excinfo.value)
    assert message.startswith("entry #2")
    assert "unknown field: 'notes'" in message
    assert "allowed: id, title, category" in message


def test_several_unknown_fields_are_listed():
    with pytest.raises(BenefitDataError, match="unknown fields") as excinfo:
        parse_benefits([dict(ENTRY, repeatYearly=True, link="https://x.kr")])
    message = str(excinfo.value)
    assert "'repeatYearly' (did you mean 'repeat_yearly'?)" in message
    assert "'link'" in message


def test_computed_fields_from_a_json_export_are_accepted():
    exported = dict(ENTRY, effective_deadline="2026-12-31", days_left=25, d_day="D-25")
    [benefit] = parse_benefits([exported])
    assert benefit.deadline == date(2026, 12, 31)


def test_repeat_yearly_rejects_a_float():
    # ``1.0 in (0, 1)`` is true; only a JSON boolean or integer 0/1 is accepted.
    with pytest.raises(BenefitDataError, match="repeat_yearly"):
        parse_benefits([dict(ENTRY, repeat_yearly=1.0)])
