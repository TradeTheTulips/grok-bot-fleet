"""Tests for the coverage ledger checker."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import ledger_check  # noqa: E402


def record(source_id: str = "example-lead-a", status: str = "covered") -> dict:
    return {
        "source_id": source_id,
        "bot": "lead-desk",
        "routine": "morning-brief",
        "status": status,
        "first_seen": "2026-12-06T07:05:00-05:00",
    }


def test_empty_list_and_example_file_pass() -> None:
    assert ledger_check.check_records([]) == []
    code = ledger_check.main([str(ROOT / "scripts" / "ledger.example.json")])
    assert code == 0


def test_missing_field_duplicate_and_blocked_are_all_reported() -> None:
    broken = record()
    del broken["routine"]
    problems = ledger_check.check_records(
        [
            record("example-a", "blocked"),
            record("example-a", "covered"),
            broken,
        ]
    )
    text = "\n".join(problems)
    assert "unresolved blocked source_id example-a" in text
    assert "duplicate source_id example-a" in text
    assert "missing routine" in text


def test_root_must_be_a_list_and_bad_status_fails() -> None:
    assert "JSON list" in ledger_check.check_records({"source_id": "example-a"})[0]
    problems = ledger_check.check_records([record(status="done")])
    assert any("bad status done" in item for item in problems)


def test_cli_prints_problems_and_exits_nonzero(tmp_path: Path, capsys) -> None:
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps([record(status="blocked")]), encoding="utf-8")
    code = ledger_check.main([str(path)])
    captured = capsys.readouterr()
    assert code == 1
    assert "unresolved blocked" in captured.out
