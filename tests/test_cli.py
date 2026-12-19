from __future__ import annotations

import json
from datetime import date
from importlib.resources import files
from pathlib import Path

import pytest

from kr_benefits_watcher import __version__
from kr_benefits_watcher.cli import DEFAULT_DATA_FILE, main
from kr_benefits_watcher.models import BenefitDataError, load_benefits

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_DATA = REPO_ROOT / "examples" / "kr_benefits_2026_12.json"
TODAY = "2026-12-06"


def write_json(tmp_path: Path, payload) -> Path:
    path = tmp_path / "benefits.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_version_flag(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--version"])
    assert excinfo.value.code == 0
    assert f"kr-benefits {__version__}" in capsys.readouterr().out


def test_help_lists_every_command(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    for command in ("list", "export-ics", "check"):
        assert command in out


def test_list_uses_bundled_example_data(capsys):
    assert main(["list", "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "# 한국 지원금·혜택 마감 요약" in out
    assert "기준일: 2026-12-06" in out
    assert "| D-4 | 2026-12-10 | 문화 |" in out
    assert "문화누리카드" in out
    assert "K-패스 대중교통 환급" in out


def test_list_within_days_filters(capsys):
    assert main(["list", "--today", TODAY, "--within-days", "14"]) == 0
    out = capsys.readouterr().out
    assert "청년문화예술패스 추가발급 신청" in out
    assert "문화누리카드" not in out
    assert "범위: 14일 이내 마감" in out


def test_list_category_filter(capsys):
    assert main(["list", "--today", TODAY, "--category", "금융"]) == 0
    out = capsys.readouterr().out
    assert "카드포인트 통합조회" in out
    assert "문화누리카드" not in out


def test_list_reads_given_file(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {
                "id": "only",
                "title": "테스트 혜택",
                "category": "기타",
                "deadline": "2026-12-31",
            }
        ],
    )
    assert main(["list", "--input", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "테스트 혜택" in out
    assert "총 1건" in out


def test_list_reports_missing_file(tmp_path, capsys):
    assert main(["list", "--input", str(tmp_path / "nope.json")]) == 1
    assert "오류:" in capsys.readouterr().err


def test_export_ics_writes_calendar(tmp_path, capsys):
    target = tmp_path / "deadlines.ics"
    assert main(["export-ics", str(EXAMPLE_DATA), "-o", str(target), "--today", TODAY]) == 0
    assert target.exists()
    content = target.read_bytes().decode("utf-8")
    assert content.startswith("BEGIN:VCALENDAR")
    assert content.count("BEGIN:VEVENT") == 7
    out = capsys.readouterr().out
    assert "7개 마감일을" in out


def test_export_ics_default_output_name(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["export-ics", str(EXAMPLE_DATA), "--today", TODAY]) == 0
    assert (tmp_path / "deadlines.ics").exists()


def test_check_accepts_valid_file(capsys):
    assert main(["check", str(EXAMPLE_DATA), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK")
    assert "전체 10건" in out
    assert "상시 3건" in out
    assert "D-4" in out


def test_check_shows_effective_deadline_for_yearly_benefit(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {
                "id": "nuri",
                "title": "문화누리카드",
                "category": "문화",
                "deadline": "2025-12-31",
                "repeat_yearly": True,
            }
        ],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    # D-25는 올해(2026-12-31) 기준이므로, 파일에 적힌 지난 날짜를 그대로 쓰면 안 됩니다.
    assert "- D-25 문화누리카드 (2026-12-31, 매년 반복)" in out
    assert "2025-12-31" not in out
    assert "마감 지남" not in out


def test_check_prints_d_day_on_the_deadline_day(tmp_path, capsys):
    path = write_json(
        tmp_path, [{"id": "today", "title": "오늘 마감", "category": "복지", "deadline": TODAY}]
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "- D-Day 오늘 마감 (2026-12-06)" in out
    assert "D-0" not in out


def test_check_sorts_soon_items_by_days_left(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {"id": "late", "title": "나중", "category": "복지", "deadline": "2026-12-31"},
            {"id": "soon", "title": "먼저", "category": "복지", "deadline": "2026-12-08"},
            {"id": "today", "title": "오늘", "category": "복지", "deadline": TODAY},
        ],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("  - ")]
    assert lines == [
        "  - D-Day 오늘 (2026-12-06)",
        "  - D-2 먼저 (2026-12-08)",
        "  - D-25 나중 (2026-12-31)",
    ]


def test_check_lists_expired_items_with_their_dates(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {"id": "gone", "title": "지난 혜택", "category": "복지", "deadline": "2026-11-30"},
            {"id": "now", "title": "이번 혜택", "category": "복지", "deadline": "2026-12-20"},
        ],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    assert "마감 지남 1건: gone (2026-11-30)" in capsys.readouterr().out


def test_check_rejects_duplicate_ids(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {"id": "same", "title": "가", "category": "문화"},
            {"id": "same", "title": "나", "category": "문화"},
        ],
    )
    assert main(["check", str(path)]) == 1
    err = capsys.readouterr().err
    assert "duplicate id" in err
    assert "same" in err


def test_check_rejects_bad_date(tmp_path, capsys):
    path = write_json(
        tmp_path, [{"id": "x", "title": "가", "category": "문화", "deadline": "2026-13-01"}]
    )
    assert main(["check", str(path)]) == 1
    assert "deadline" in capsys.readouterr().err


def test_invalid_json_is_rejected(tmp_path, capsys):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    assert main(["check", str(path)]) == 1
    assert "invalid JSON" in capsys.readouterr().err


def test_wrong_shape_is_rejected(tmp_path):
    path = write_json(tmp_path, {"items": []})
    with pytest.raises(BenefitDataError):
        load_benefits(path)


def test_examples_file_matches_packaged_data():
    packaged = files("kr_benefits_watcher").joinpath("data", DEFAULT_DATA_FILE)
    assert packaged.read_bytes() == EXAMPLE_DATA.read_bytes()


def test_example_dataset_is_fully_valid():
    benefits = load_benefits(EXAMPLE_DATA)
    assert len(benefits) == 10
    ids = [benefit.id for benefit in benefits]
    assert len(ids) == len(set(ids))
    assert all(benefit.official_url for benefit in benefits)


def test_dataset_includes_verified_december_2026_additions():
    benefits = {benefit.id: benefit for benefit in load_benefits(EXAMPLE_DATA)}
    for identifier in (
        "national-learning-card",
        "fresh-start-fund",
        "kepco-efficient-appliance",
    ):
        assert identifier in benefits
        assert benefits[identifier].official_url
    assert benefits["national-learning-card"].deadline is None
    assert benefits["national-learning-card"].source_org == "고용노동부"
    assert benefits["fresh-start-fund"].deadline == date(2026, 12, 31)
    assert benefits["kepco-efficient-appliance"].deadline == date(2026, 12, 31)


# -------------------------------------------------------------- new in 0.3.0
def test_list_search_filters_by_keyword(capsys):
    assert main(["list", "--today", TODAY, "-q", "청년"]) == 0
    out = capsys.readouterr().out
    assert "청년문화예술패스 추가발급 신청" in out
    assert "청년문화예술패스 포인트 결제" in out
    assert "문화누리카드" not in out
    assert '범위: 전체 · 검색어 "청년"' in out


def test_list_search_without_a_match_shows_the_empty_message(capsys):
    assert main(["list", "--today", TODAY, "--search", "없는말"]) == 0
    out = capsys.readouterr().out
    assert "조건에 맞는 항목이 없습니다." in out


def test_list_include_expired_adds_past_deadlines(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {"id": "gone", "title": "지난 혜택", "category": "복지", "deadline": "2026-11-30"},
            {"id": "now", "title": "이번 혜택", "category": "복지", "deadline": "2026-12-20"},
        ],
    )
    assert main(["list", "--input", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "지난 혜택" not in out
    assert "지난 마감 포함" not in out

    assert main(["list", "--input", str(path), "--today", TODAY, "--include-expired"]) == 0
    out = capsys.readouterr().out
    assert "지난 혜택" in out
    assert "D+6" in out
    assert "지난 마감 포함" in out


def test_list_warns_about_an_unknown_category(capsys):
    assert main(["list", "--today", TODAY, "--category", "문화누리"]) == 0
    captured = capsys.readouterr()
    assert "경고: 데이터에 없는 분야입니다: 문화누리" in captured.err
    assert "사용 가능: 건강, 고용" in captured.err
    assert "조건에 맞는 항목이 없습니다." in captured.out


def test_list_does_not_warn_for_a_known_category(capsys):
    assert main(["list", "--today", TODAY, "--category", "문화"]) == 0
    assert capsys.readouterr().err == ""


def test_list_rejects_a_lenient_today_value(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["list", "--today", "20261206"])
    assert excinfo.value.code == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_rejects_a_lenient_deadline_in_the_data(tmp_path, capsys):
    path = write_json(
        tmp_path, [{"id": "x", "title": "가", "category": "문화", "deadline": "20261231"}]
    )
    assert main(["check", str(path)]) == 1
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_check_uses_bundled_data_without_a_file(capsys):
    assert main(["check", "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK")
    assert "전체 10건" in out


def test_check_json_reports_the_same_counts(capsys):
    assert main(["check", "--json", "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert not out.startswith("OK")
    payload = json.loads(out)
    assert payload["ok"] is True
    assert payload["today"] == TODAY
    assert payload["count"] == 10
    assert payload["upcoming"] == 7
    assert payload["soon"] == 7
    assert payload["ongoing"] == 3
    assert payload["expired"] == []
    assert payload["categories"][:2] == ["건강", "고용"]
    first = payload["soon_items"][0]
    assert first["id"] == "youth-culture-pass-signup"
    assert first["days_left"] == 4
    assert first["d_day"] == "D-4"


def test_check_json_lists_expired_entries(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [{"id": "gone", "title": "지난 혜택", "category": "복지", "deadline": "2026-11-30"}],
    )
    assert main(["check", str(path), "--json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["input"] == str(path)
    assert payload["expired"] == [
        {
            "id": "gone",
            "title": "지난 혜택",
            "category": "복지",
            "deadline": "2026-11-30",
            "repeat_yearly": False,
            "days_left": -6,
            "d_day": "D+6",
        }
    ]


def test_export_ics_without_a_file_uses_bundled_data(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert main(["export-ics", "-o", "bundled.ics", "--today", TODAY]) == 0
    content = (tmp_path / "bundled.ics").read_bytes().decode("utf-8")
    assert content.count("BEGIN:VEVENT") == 7


def test_export_ics_remind_days_writes_alarms(tmp_path, capsys):
    target = tmp_path / "reminded.ics"
    assert (
        main(
            [
                "export-ics",
                str(EXAMPLE_DATA),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--within-days",
                "10",
                "--remind-days",
                "7",
                "--remind-days",
                "1",
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.count("BEGIN:VALARM") == 2
    assert "TRIGGER:-P7D" in content
    assert "TRIGGER:-P1D" in content
    assert "알림: 마감 7일 전, 1일 전" in capsys.readouterr().out


def test_export_ics_without_remind_days_has_no_alarms(tmp_path, capsys):
    target = tmp_path / "plain.ics"
    assert main(["export-ics", str(EXAMPLE_DATA), "-o", str(target), "--today", TODAY]) == 0
    assert "VALARM" not in target.read_bytes().decode("utf-8")
    assert "알림:" not in capsys.readouterr().out


def test_export_ics_rejects_a_negative_reminder(tmp_path, capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["export-ics", str(EXAMPLE_DATA), "--remind-days", "-1"])
    assert excinfo.value.code == 2


def test_export_ics_search_filter(tmp_path, capsys):
    target = tmp_path / "energy.ics"
    assert (
        main(
            [
                "export-ics",
                str(EXAMPLE_DATA),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--search",
                "에너지",
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.count("BEGIN:VEVENT") == 2
    assert "에너지바우처" in content
    assert "문화누리카드" not in content


# ----------------------------------------------------------- new in 0.4.0
def test_list_accepts_a_positional_file_like_export_ics(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {
                "id": "only",
                "title": "테스트 혜택",
                "category": "기타",
                "deadline": "2026-12-31",
            }
        ],
    )
    assert main(["list", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "테스트 혜택" in out
    assert "문화누리카드" not in out


def test_list_rejects_two_different_input_files(tmp_path, capsys):
    first = write_json(tmp_path, [])
    second = tmp_path / "other.json"
    second.write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["list", str(first), "--input", str(second)])
    assert excinfo.value.code == 2
    assert "--input" in capsys.readouterr().err


def test_list_accepts_the_same_file_in_both_places(tmp_path, capsys):
    path = write_json(
        tmp_path, [{"id": "only", "title": "테스트 혜택", "category": "기타"}]
    )
    assert main(["list", str(path), "--input", str(path), "--today", TODAY]) == 0
    assert "테스트 혜택" in capsys.readouterr().out


def test_list_rejects_a_typo_in_a_field_name(tmp_path, capsys):
    # "deadLine"을 모른 채 넘기면 마감이 사라져 상시 혜택으로 조용히 바뀝니다.
    path = write_json(
        tmp_path,
        [{"id": "a", "title": "혜택", "category": "문화", "deadLine": "2026-12-31"}],
    )
    assert main(["list", str(path), "--today", TODAY]) == 1
    err = capsys.readouterr().err
    assert "unknown field" in err
    assert "did you mean 'deadline'" in err


def test_check_warns_about_suspicious_entries_without_failing(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {
                "id": "gone",
                "title": "링크 없는 혜택",
                "category": "복지",
                "deadline": "2026-12-20",
            },
            {
                "id": "loop",
                "title": "반복만 하는 혜택",
                "category": "복지",
                "repeat_yearly": True,
            },
            {
                "id": "dup1",
                "title": "같은 이름",
                "category": "복지",
                "official_url": "https://a.kr",
            },
            {
                "id": "dup2",
                "title": "같은 이름",
                "category": "복지",
                "official_url": "https://b.kr",
            },
        ],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK")
    assert "경고 4건" in out
    assert "    - [missing-official-url] gone: " in out
    assert "    - [repeat-yearly-without-deadline] loop: " in out
    assert "    - [duplicate-title] 제목이 같은 항목이 2건 있습니다: 같은 이름 (dup1, dup2)" in out


def test_check_lists_warnings_without_disturbing_the_soon_list(tmp_path, capsys):
    # 경고 줄은 soon 목록 필터("  - ")에 섞이지 않아야 합니다.
    path = write_json(
        tmp_path,
        [{"id": "only", "title": "혜택", "category": "복지", "deadline": "2026-12-08"}],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("  - ")]
    assert lines == ["  - D-2 혜택 (2026-12-08)"]


def test_check_json_lists_warnings(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [{"id": "gone", "title": "혜택", "category": "복지", "deadline": "2026-12-20"}],
    )
    assert main(["check", str(path), "--json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["warning_count"] == 1
    assert payload["warnings"] == [
        {
            "code": "missing-official-url",
            "id": "gone",
            "message": "gone: 공식 안내 주소(official_url)가 비어 있습니다",
        }
    ]


def test_check_strict_fails_on_warnings(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [{"id": "gone", "title": "혜택", "category": "복지", "deadline": "2026-12-20"}],
    )
    assert main(["check", str(path), "--strict", "--today", TODAY]) == 1
    assert "경고 1건" in capsys.readouterr().out

    assert main(["check", str(path), "--strict", "--json", "--today", TODAY]) == 1
    assert json.loads(capsys.readouterr().out)["warning_count"] == 1


def test_check_without_strict_ignores_warnings_for_the_exit_code(tmp_path):
    path = write_json(
        tmp_path,
        [{"id": "gone", "title": "혜택", "category": "복지", "deadline": "2026-12-20"}],
    )
    assert main(["check", str(path), "--today", TODAY]) == 0


def test_check_strict_passes_the_bundled_dataset(capsys):
    assert main(["check", "--strict", "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert out.startswith("OK")
    assert "경고" not in out


def test_check_json_has_no_warnings_for_the_bundled_dataset(capsys):
    assert main(["check", "--json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["warning_count"] == 0
    assert payload["warnings"] == []
