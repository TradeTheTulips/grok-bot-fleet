#!/usr/bin/env python3
"""Compare a heartbeat log with an expected schedule.

Prints one line per miss or error. Exits 0 when every due routine has a
latest status of ok or no-change. Exits 1 when it finds a miss, an error,
or a damaged log. Exits 2 when the schedule or --now cannot be read.

The latest line on the due date decides. An earlier error followed by ok
or no-change counts as recovered. Times are compared in the schedule offset.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import yaml

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
DUE = re.compile(r"^(\d{2}):(\d{2})$")
OFFSET = re.compile(r"^([+-])(\d{2}):(\d{2})$")
SUCCESS = {"ok", "no-change"}
STATUSES = SUCCESS | {"error"}
# datetime.weekday: Monday is 0, Sunday is 6.
WEEKDAYS = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
}


class ScheduleError(ValueError):
    """The schedule file or --now could not be used."""


@dataclass(frozen=True)
class Routine:
    bot: str
    routine: str
    cadence: str
    due_time: time
    weekday: int | None = None


@dataclass(frozen=True)
class Schedule:
    tz: timezone
    grace: timedelta
    routines: tuple[Routine, ...]


@dataclass(frozen=True)
class Beat:
    when: datetime
    bot: str
    routine: str
    status: str
    note: str
    index: int


def parse_offset(value: object) -> timezone:
    if not isinstance(value, str) or OFFSET.fullmatch(value.strip()) is None:
        raise ScheduleError('timezone_offset must look like "-05:00"')
    sign, hours, minutes = OFFSET.fullmatch(value.strip()).groups()
    if int(hours) > 14 or int(minutes) > 59:
        raise ScheduleError("timezone_offset is out of range")
    delta = timedelta(hours=int(hours), minutes=int(minutes))
    if sign == "-":
        delta = -delta
    return timezone(delta)


def parse_due_by(value: object, where: str) -> time:
    if not isinstance(value, str) or DUE.fullmatch(value) is None:
        raise ScheduleError(f'{where} due_by must be HH:MM, for example "07:30"')
    hours, minutes = (int(part) for part in value.split(":"))
    if hours > 23 or minutes > 59:
        raise ScheduleError(f"{where} due_by is out of range")
    return time(hours, minutes)


def parse_weekday(value: object, where: str) -> int:
    if not isinstance(value, str) or value.strip().lower() not in WEEKDAYS:
        raise ScheduleError(f"{where} weekday must be a day name, such as sun")
    return WEEKDAYS[value.strip().lower()]


def slug_field(value: object, where: str) -> str:
    if not isinstance(value, str) or SLUG.fullmatch(value) is None:
        raise ScheduleError(f"{where} must be a lowercase slug")
    return value


def parse_routine(item: object, index: int) -> Routine:
    where = f"routine {index}"
    if not isinstance(item, dict):
        raise ScheduleError(f"{where} must be a mapping")
    bot = slug_field(item.get("bot"), f"{where} bot")
    routine = slug_field(item.get("routine"), f"{where} routine")
    cadence = item.get("cadence")
    if cadence not in ("daily", "weekly"):
        raise ScheduleError(f"{where} cadence must be daily or weekly")
    due_time = parse_due_by(item.get("due_by"), where)
    weekday = None
    if cadence == "weekly":
        weekday = parse_weekday(item.get("weekday"), where)
    elif item.get("weekday") not in (None, ""):
        raise ScheduleError(f"{where} is daily and does not take weekday")
    return Routine(bot, routine, cadence, due_time, weekday)


def load_schedule(path: Path) -> Schedule:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ScheduleError(str(exc)) from exc
    except yaml.YAMLError as exc:
        raise ScheduleError(f"invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ScheduleError("schedule root must be a mapping")
    tz = parse_offset(raw.get("timezone_offset"))
    grace_raw = raw.get("grace_minutes", 0)
    if isinstance(grace_raw, bool) or not isinstance(grace_raw, int) or grace_raw < 0:
        raise ScheduleError("grace_minutes must be a non-negative integer")
    routines_raw = raw.get("routines")
    if not isinstance(routines_raw, list) or not routines_raw:
        raise ScheduleError("routines must be a non-empty list")
    routines = tuple(
        parse_routine(item, index) for index, item in enumerate(routines_raw)
    )
    return Schedule(tz=tz, grace=timedelta(minutes=grace_raw), routines=routines)


def resolve_now(value: str | None, tz: timezone) -> datetime:
    if value is None:
        return datetime.now(tz)
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ScheduleError("now must be ISO-8601 with an offset") from exc
    if parsed.tzinfo is None:
        raise ScheduleError("now must include an offset")
    return parsed.astimezone(tz)


def last_due(now: datetime, routine: Routine, grace: timedelta) -> datetime:
    """Most recent due instant that is already past the grace window.

    `now` must already be in the schedule's offset.
    """
    due = datetime.combine(now.date(), routine.due_time, tzinfo=now.tzinfo)
    if routine.cadence == "weekly":
        delta_days = (now.weekday() - routine.weekday) % 7
        due -= timedelta(days=delta_days)
        if now < due + grace:
            due -= timedelta(days=7)
        return due
    if now < due + grace:
        due -= timedelta(days=1)
    return due


def parse_log(text: str) -> tuple[list[Beat], list[str]]:
    beats: list[Beat] = []
    problems: list[str] = []
    for index, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip() or raw.startswith("#"):
            continue
        parts = raw.split("\t")
        if len(parts) != 5:
            problems.append(f"ERROR log line {index}: expected 5 tab-separated fields")
            continue
        stamp, bot, routine, status, note = parts
        try:
            when = datetime.fromisoformat(stamp)
        except ValueError:
            problems.append(f"ERROR log line {index}: bad timestamp")
            continue
        if when.tzinfo is None:
            problems.append(f"ERROR log line {index}: timestamp needs an offset")
            continue
        if SLUG.fullmatch(bot) is None or SLUG.fullmatch(routine) is None:
            problems.append(f"ERROR log line {index}: bad bot or routine slug")
            continue
        if status not in STATUSES:
            problems.append(f"ERROR log line {index}: bad status")
            continue
        beats.append(Beat(when, bot, routine, status, note, index))
    return beats, problems


def evaluate(schedule: Schedule, beats: list[Beat], now: datetime) -> list[str]:
    local_now = now.astimezone(schedule.tz)
    findings: list[str] = []
    for routine in schedule.routines:
        due = last_due(local_now, routine, schedule.grace)
        due_label = due.isoformat(timespec="seconds")
        matched = [
            beat
            for beat in beats
            if beat.bot == routine.bot
            and beat.routine == routine.routine
            and beat.when.astimezone(schedule.tz).date() == due.date()
        ]
        if not matched:
            findings.append(f"MISS {routine.bot} {routine.routine} due {due_label}")
            continue
        latest = max(matched, key=lambda beat: (beat.when, beat.index))
        if latest.status in SUCCESS:
            continue
        suffix = f" note: {latest.note}" if latest.note else ""
        findings.append(f"ERROR {routine.bot} {routine.routine} due {due_label}{suffix}")
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare a heartbeat log with an expected schedule."
    )
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--schedule", required=True, type=Path)
    parser.add_argument(
        "--now",
        default=None,
        help="ISO-8601 time with an offset. Default: current time.",
    )
    args = parser.parse_args(argv)
    try:
        schedule = load_schedule(args.schedule)
        now = resolve_now(args.now, schedule.tz)
    except ScheduleError as exc:
        print(f"heartbeat_watch: {exc}", file=sys.stderr)
        return 2
    if not args.log.is_file():
        print(f"ERROR log missing {args.log}")
        return 1
    try:
        text = args.log.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ERROR log unreadable {args.log}: {exc}")
        return 1
    beats, log_problems = parse_log(text)
    findings = log_problems + evaluate(schedule, beats, now)
    if not findings:
        print("ok")
        return 0
    print("\n".join(findings))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
