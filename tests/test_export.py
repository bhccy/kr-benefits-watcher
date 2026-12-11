from __future__ import annotations

import json
from pathlib import Path

import pytest

from kr_benefits_watcher.cli import main
from kr_benefits_watcher.models import load_benefits

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_DATA = REPO_ROOT / "examples" / "kr_benefits_2026_12.json"
TODAY = "2026-12-06"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(tmp_path: Path, payload) -> Path:
    path = tmp_path / "benefits.json"
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


# --------------------------------------------------------------------- JSON out
def test_list_json_on_stdout(capsys):
    assert main(["list", "--format", "json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["generated_at"] == "2026-12-06"
    assert payload["count"] == 10
    assert len(payload["benefits"]) == 10
    first = payload["benefits"][0]
    assert first["id"] == "youth-culture-pass-signup"
    assert first["days_left"] == 4
    assert first["d_day"] == "D-4"
    assert first["effective_deadline"] == "2026-12-10"


def test_list_json_marks_ongoing_benefits(capsys):
    assert main(["list", "--format", "json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    ongoing = [item for item in payload["benefits"] if item["deadline"] is None]
    assert ongoing, "상시 항목이 하나는 있어야 합니다"
    for item in ongoing:
        assert item["days_left"] is None
        assert item["d_day"] == "상시"
        assert item["effective_deadline"] is None


def test_list_json_sorts_by_days_left(capsys):
    assert main(["list", "--format", "json", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    dated = [item["days_left"] for item in payload["benefits"] if item["days_left"] is not None]
    assert dated == sorted(dated)


def test_list_json_applies_filters(capsys):
    assert main(["list", "--format", "json", "--within-days", "14", "--today", TODAY]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["within_days"] == 14
    assert payload["count"] == 1
    assert payload["benefits"][0]["id"] == "youth-culture-pass-signup"


def test_list_json_output_file_round_trips(tmp_path, capsys):
    target = tmp_path / "out" / "deadlines.json"
    assert main(["list", "--format", "json", "-o", str(target), "--today", TODAY]) == 0
    assert target.exists()
    assert "저장했습니다" in capsys.readouterr().out

    payload = read_json(target)
    assert payload["title"] == "한국 지원금·혜택 마감 요약"

    # 내보낸 JSON은 --input으로 그대로 다시 읽을 수 있어야 합니다.
    reloaded = load_benefits(target)
    assert len(reloaded) == payload["count"]
    assert [item.id for item in reloaded] == [item["id"] for item in payload["benefits"]]


def test_list_markdown_output_file(tmp_path, capsys):
    target = tmp_path / "deadlines.md"
    assert main(["list", "-o", str(target), "--today", TODAY]) == 0
    text = target.read_text(encoding="utf-8")
    assert text.startswith("# 한국 지원금·혜택 마감 요약")
    assert "| D-4 | 2026-12-10 | 문화 |" in text
    assert "저장했습니다" in capsys.readouterr().out


def test_list_rejects_unknown_format(capsys):
    with pytest.raises(SystemExit) as excinfo:
        main(["list", "--format", "xml"])
    assert excinfo.value.code == 2
    assert "markdown" in capsys.readouterr().err


def test_list_format_accepts_md_alias(capsys):
    assert main(["list", "--format", "md", "--today", TODAY]) == 0
    assert capsys.readouterr().out.startswith("# 한국 지원금·혜택 마감 요약")


# ------------------------------------------------------------------ filtered ICS
def test_export_ics_within_days_limits_events(tmp_path, capsys):
    target = tmp_path / "soon.ics"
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
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.count("BEGIN:VEVENT") == 1
    assert "SUMMARY:청년문화예술패스 추가발급 신청 마감" in content
    assert "1개 마감일을" in capsys.readouterr().out


def test_export_ics_category_filter(tmp_path, capsys):
    target = tmp_path / "culture.ics"
    assert (
        main(
            [
                "export-ics",
                str(EXAMPLE_DATA),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--category",
                "문화",
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.count("BEGIN:VEVENT") == 3
    assert "CATEGORIES:문화" in content
    assert "3개 마감일을" in capsys.readouterr().out


def test_export_ics_filter_can_leave_no_events(tmp_path, capsys):
    target = tmp_path / "none.ics"
    # 교통 분야는 상시 항목뿐이라 마감 일정이 만들어지지 않습니다.
    assert (
        main(
            [
                "export-ics",
                str(EXAMPLE_DATA),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--category",
                "교통",
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.startswith("BEGIN:VCALENDAR")
    assert "BEGIN:VEVENT" not in content
    assert "0개 마감일을" in capsys.readouterr().out


def test_export_ics_include_expired(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {"id": "gone", "title": "지난 혜택", "category": "복지", "deadline": "2026-11-30"},
            {"id": "now", "title": "이번 혜택", "category": "복지", "deadline": "2026-12-20"},
        ],
    )
    without = tmp_path / "without.ics"
    assert main(["export-ics", str(path), "-o", str(without), "--today", TODAY]) == 0
    assert without.read_bytes().decode("utf-8").count("BEGIN:VEVENT") == 1

    with_expired = tmp_path / "with.ics"
    assert (
        main(
            [
                "export-ics",
                str(path),
                "-o",
                str(with_expired),
                "--today",
                TODAY,
                "--include-expired",
            ]
        )
        == 0
    )
    assert with_expired.read_bytes().decode("utf-8").count("BEGIN:VEVENT") == 2


def test_export_ics_within_days_ignores_expired_outside_window(tmp_path, capsys):
    path = write_json(
        tmp_path,
        [
            {
                "id": "ancient",
                "title": "아주 오래전 마감",
                "category": "복지",
                "deadline": "2025-01-31",
            },
            {"id": "now", "title": "이번 혜택", "category": "복지", "deadline": "2026-12-08"},
        ],
    )
    target = tmp_path / "window.ics"
    assert (
        main(
            [
                "export-ics",
                str(path),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--within-days",
                "5",
                "--include-expired",
            ]
        )
        == 0
    )
    content = target.read_bytes().decode("utf-8")
    assert content.count("BEGIN:VEVENT") == 1
    assert "DTSTART;VALUE=DATE:20261208" in content
    assert "1개 마감일을" in capsys.readouterr().out


def test_export_ics_calendar_name_still_supported(tmp_path):
    target = tmp_path / "named.ics"
    assert (
        main(
            [
                "export-ics",
                str(EXAMPLE_DATA),
                "-o",
                str(target),
                "--today",
                TODAY,
                "--calendar-name",
                "연말 마감",
            ]
        )
        == 0
    )
    assert "X-WR-CALNAME:연말 마감" in target.read_bytes().decode("utf-8")
