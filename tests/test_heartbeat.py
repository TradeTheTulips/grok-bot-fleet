"""Tests for the heartbeat log and the schedule watcher."""

from __future__ import annotations

import subprocess
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import heartbeat  # noqa: E402
import heartbeat_watch  # noqa: E402

OFFSET = timezone(timedelta(hours=-5))


def daily_schedule(grace_minutes: int = 15) -> heartbeat_watch.Schedule:
    return heartbeat_watch.Schedule(
        tz=OFFSET,
        grace=timedelta(minutes=grace_minutes),
        routines=(
            heartbeat_watch.Routine("lead-desk", "morning-brief", "daily", time(7, 30)),
        ),
    )


def beat(stamp: str, status: str, note: str = "", index: int = 1) -> heartbeat_watch.Beat:
    return heartbeat_watch.Beat(
        when=datetime.fromisoformat(stamp),
        bot="lead-desk",
        routine="morning-brief",
        status=status,
        note=note,
        index=index,
    )


def test_append_writes_five_fields_and_keeps_the_previous_line(tmp_path: Path) -> None:
    log = tmp_path / "heartbeats.log"
    first = heartbeat.append_heartbeat(
        log,
        "lead-desk",
        "morning-brief",
        "ok",
        "example brief",
        "2026-12-07T07:05:00-05:00",
    )
    second = heartbeat.append_heartbeat(
        log,
        "work-mail",
        "inbox-watch",
        "no-change",
        "",
        "2026-12-07T07:40:00-05:00",
    )
    text = log.read_text(encoding="utf-8")
    assert text == first + second
    lines = text.splitlines()
    assert lines[0].split("\t") == [
        "2026-12-07T07:05:00-05:00",
        "lead-desk",
        "morning-brief",
        "ok",
        "example brief",
    ]
    assert lines[1].split("\t") == [
        "2026-12-07T07:40:00-05:00",
        "work-mail",
        "inbox-watch",
        "no-change",
        "",
    ]


def test_bad_status_is_refused_and_writes_nothing(tmp_path: Path) -> None:
    log = tmp_path / "heartbeats.log"
    code = heartbeat.main(
        ["--log", str(log), "--bot", "lead-desk", "--routine", "morning-brief", "--status", "fine"]
    )
    assert code == 2
    assert not log.exists()


def test_watch_passes_on_ok_and_on_no_change() -> None:
    schedule = daily_schedule()
    now = datetime.fromisoformat("2026-12-07T12:00:00-05:00")
    assert heartbeat_watch.evaluate(schedule, [beat("2026-12-07T07:05:00-05:00", "ok")], now) == []
    assert (
        heartbeat_watch.evaluate(
            schedule, [beat("2026-12-07T07:05:00-05:00", "no-change")], now
        )
        == []
    )


def test_watch_reports_a_miss_and_an_error() -> None:
    schedule = daily_schedule()
    now = datetime.fromisoformat("2026-12-07T12:00:00-05:00")
    assert heartbeat_watch.evaluate(schedule, [], now) == [
        "MISS lead-desk morning-brief due 2026-12-07T07:30:00-05:00"
    ]
    findings = heartbeat_watch.evaluate(
        schedule,
        [beat("2026-12-07T07:31:00-05:00", "error", "source down")],
        now,
    )
    assert findings == [
        "ERROR lead-desk morning-brief due 2026-12-07T07:30:00-05:00 note: source down"
    ]


def test_grace_still_accepts_the_previous_period() -> None:
    schedule = daily_schedule(grace_minutes=15)
    now = datetime.fromisoformat("2026-12-07T07:40:00-05:00")
    findings = heartbeat_watch.evaluate(
        schedule, [beat("2026-12-06T07:10:00-05:00", "ok")], now
    )
    assert findings == []


def test_after_grace_a_missing_today_line_is_a_miss() -> None:
    schedule = daily_schedule(grace_minutes=15)
    now = datetime.fromisoformat("2026-12-07T07:45:00-05:00")
    findings = heartbeat_watch.evaluate(
        schedule, [beat("2026-12-06T07:10:00-05:00", "ok")], now
    )
    assert findings == ["MISS lead-desk morning-brief due 2026-12-07T07:30:00-05:00"]


def test_a_later_ok_recovers_an_earlier_error() -> None:
    schedule = daily_schedule()
    now = datetime.fromisoformat("2026-12-07T12:00:00-05:00")
    beats = [
        beat("2026-12-07T07:00:00-05:00", "error", "first try", index=1),
        beat("2026-12-07T07:20:00-05:00", "ok", "retried", index=2),
    ]
    assert heartbeat_watch.evaluate(schedule, beats, now) == []


def test_weekly_due_and_grace_step_back_a_week() -> None:
    routine = heartbeat_watch.Routine(
        "chief-of-staff", "rules-drift", "weekly", time(18, 0), weekday=6
    )
    schedule = heartbeat_watch.Schedule(
        tz=OFFSET, grace=timedelta(minutes=15), routines=(routine,)
    )
    monday = datetime.fromisoformat("2026-12-07T12:00:00-05:00")
    sunday_beat = heartbeat_watch.Beat(
        datetime.fromisoformat("2026-12-06T18:05:00-05:00"),
        "chief-of-staff",
        "rules-drift",
        "ok",
        "",
        1,
    )
    assert heartbeat_watch.evaluate(schedule, [sunday_beat], monday) == []
    assert heartbeat_watch.evaluate(schedule, [], monday) == [
        "MISS chief-of-staff rules-drift due 2026-12-06T18:00:00-05:00"
    ]
    # Sunday 18:10 is still inside the 15-minute grace after an 18:00 due time.
    during_grace = datetime.fromisoformat("2026-12-06T18:10:00-05:00")
    prior = heartbeat_watch.Beat(
        datetime.fromisoformat("2026-11-29T18:05:00-05:00"),
        "chief-of-staff",
        "rules-drift",
        "ok",
        "",
        1,
    )
    assert heartbeat_watch.evaluate(schedule, [prior], during_grace) == []


def test_date_is_the_schedule_offset_not_the_line_offset() -> None:
    schedule = daily_schedule()
    now = datetime.fromisoformat("2026-12-07T12:00:00-05:00")
    # 04:00+00:00 is still the previous local date at -05:00.
    early = beat("2026-12-07T04:00:00+00:00", "ok")
    assert heartbeat_watch.evaluate(schedule, [early], now) == [
        "MISS lead-desk morning-brief due 2026-12-07T07:30:00-05:00"
    ]


def test_example_files_pass_for_the_documented_instant() -> None:
    code = heartbeat_watch.main(
        [
            "--log",
            str(ROOT / "scripts" / "heartbeats.example.log"),
            "--schedule",
            str(ROOT / "scripts" / "schedule.example.yaml"),
            "--now",
            "2026-12-07T20:00:00-05:00",
        ]
    )
    assert code == 0


def test_cli_appends_and_watcher_exits_nonzero_on_a_miss(tmp_path: Path) -> None:
    log = tmp_path / "heartbeats.log"
    appended = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "heartbeat.py"),
            "--log",
            str(log),
            "--bot",
            "lead-desk",
            "--routine",
            "morning-brief",
            "--status",
            "ok",
            "--note",
            "example",
            "--time",
            "2026-12-07T07:05:00-05:00",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert appended.returncode == 0
    watched = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "heartbeat_watch.py"),
            "--log",
            str(log),
            "--schedule",
            str(ROOT / "scripts" / "schedule.example.yaml"),
            "--now",
            "2026-12-07T20:00:00-05:00",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert watched.returncode == 1
    assert "MISS work-mail inbox-watch" in watched.stdout
    assert "MISS chief-of-staff rules-drift" in watched.stdout


def test_a_damaged_log_line_is_an_error(tmp_path: Path) -> None:
    log = tmp_path / "heartbeats.log"
    log.write_text("this is not a heartbeat\n", encoding="utf-8")
    code = heartbeat_watch.main(
        [
            "--log",
            str(log),
            "--schedule",
            str(ROOT / "scripts" / "schedule.example.yaml"),
            "--now",
            "2026-12-07T20:00:00-05:00",
        ]
    )
    assert code == 1


def test_example_schedule_rows() -> None:
    schedule = heartbeat_watch.load_schedule(ROOT / "scripts" / "schedule.example.yaml")
    assert [(item.bot, item.routine, item.cadence) for item in schedule.routines] == [
        ("lead-desk", "morning-brief", "daily"),
        ("work-mail", "inbox-watch", "daily"),
        ("chief-of-staff", "rules-drift", "weekly"),
    ]
    assert schedule.routines[2].weekday == 6
    assert schedule.grace == timedelta(minutes=15)
