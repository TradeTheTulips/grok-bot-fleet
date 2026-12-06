#!/usr/bin/env python3
"""Append one fleet heartbeat line.

Line format, tab-separated:

    timestamp    bot    routine    status    note

status is ok, no-change, or error.
The timestamp includes the owner's local offset.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

STATUSES = ("ok", "no-change", "error")
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


class HeartbeatError(ValueError):
    """The heartbeat line was refused before it was written."""


def check_slug(value: str, field: str) -> str:
    if not isinstance(value, str) or SLUG.fullmatch(value) is None:
        raise HeartbeatError(
            f"{field} must be a short lowercase slug of letters, digits, and hyphens"
        )
    return value


def check_status(value: str) -> str:
    if value not in STATUSES:
        raise HeartbeatError("status must be ok, no-change, or error")
    return value


def check_note(value: str) -> str:
    note = "" if value is None else str(value).strip()
    if any(char in note for char in ("\n", "\r", "\t")):
        raise HeartbeatError("note must be a single line with no tabs")
    return note


def check_timestamp(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise HeartbeatError(
            "time must be ISO-8601 with an offset, such as 2026-12-07T07:05:00-05:00"
        ) from exc
    if parsed.tzinfo is None:
        raise HeartbeatError("time must include the owner's local offset")
    return parsed.isoformat(timespec="seconds")


def append_heartbeat(
    log_path: Path,
    bot: str,
    routine: str,
    status: str,
    note: str = "",
    when: str | None = None,
) -> str:
    """Append one line. Returns the line, including its trailing newline."""
    bot = check_slug(bot, "bot")
    routine = check_slug(routine, "routine")
    status = check_status(status)
    note = check_note(note)
    if when is None:
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    else:
        stamp = check_timestamp(when)
    line = f"{stamp}\t{bot}\t{routine}\t{status}\t{note}\n"
    path = Path(log_path)
    if not path.parent.exists():
        raise HeartbeatError(f"log directory does not exist: {path.parent}")
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
    return line


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Append one fleet heartbeat line.")
    parser.add_argument("--log", required=True, type=Path)
    parser.add_argument("--bot", required=True)
    parser.add_argument("--routine", required=True)
    parser.add_argument("--status", required=True)
    parser.add_argument("--note", default="")
    parser.add_argument(
        "--time",
        default=None,
        help="ISO-8601 time with an offset. Default: now in the machine zone.",
    )
    args = parser.parse_args(argv)
    try:
        append_heartbeat(
            args.log, args.bot, args.routine, args.status, args.note, args.time
        )
    except HeartbeatError as exc:
        print(f"heartbeat: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
