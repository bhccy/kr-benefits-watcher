from __future__ import annotations

import json
from datetime import date
from importlib.resources import files
from pathlib import Path

import pytest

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
    assert "0.2.0" in capsys.readouterr().out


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
