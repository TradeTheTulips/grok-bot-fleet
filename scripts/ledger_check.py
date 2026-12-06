#!/usr/bin/env python3
"""Validate a coverage ledger.

The ledger is a JSON list of records. Required fields:

    source_id, bot, routine, status, first_seen

status is "covered" or "blocked". A blocked record is unresolved and fails
the check, so a strong claim with a missing source stays visible.
Duplicate source_id values fail the check. Extra fields are ignored.

Exits 0 and prints ok when the list is clean, including when it is empty.
Exits 1 and prints one line per problem otherwise.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

REQUIRED = ("source_id", "bot", "routine", "status", "first_seen")
ALLOWED_STATUS = {"covered", "blocked"}
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")
SOURCE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,80}$")


def _text(record: dict, field: str) -> str | None:
    value = record.get(field, None)
    if not isinstance(value, str):
        return None
    return value.strip()


def check_records(records: object) -> list[str]:
    """Return a list of problems. An empty list means the ledger is valid."""
    if not isinstance(records, list):
        return ["root: expected a JSON list of records"]
    problems: list[str] = []
    seen: dict[str, int] = {}
    for index, record in enumerate(records):
        where = f"item {index}"
        if not isinstance(record, dict):
            problems.append(f"{where}: expected an object")
            continue
        values: dict[str, str | None] = {}
        for field in REQUIRED:
            if field not in record:
                problems.append(f"{where}: missing {field}")
                values[field] = None
                continue
            text = _text(record, field)
            values[field] = text
            if text is None:
                problems.append(f"{where}: {field} must be a string")
            elif text == "":
                problems.append(f"{where}: blank {field}")
        source_id = values.get("source_id")
        if source_id:
            if SOURCE_ID.fullmatch(source_id) is None:
                problems.append(f"{where}: bad source_id")
            elif source_id in seen:
                problems.append(
                    f"{where}: duplicate source_id {source_id} "
                    f"(first at item {seen[source_id]})"
                )
            else:
                seen[source_id] = index
        for field in ("bot", "routine"):
            text = values.get(field)
            if text and SLUG.fullmatch(text) is None:
                problems.append(f"{where}: bad {field}")
        status = values.get("status")
        if status:
            if status not in ALLOWED_STATUS:
                problems.append(f"{where}: bad status {status}")
            elif status == "blocked":
                label = source_id or "?"
                problems.append(f"{where}: unresolved blocked source_id {label}")
        first_seen = values.get("first_seen")
        if first_seen:
            try:
                parsed = datetime.fromisoformat(first_seen)
            except ValueError:
                parsed = None
            if parsed is None or parsed.tzinfo is None:
                problems.append(
                    f"{where}: first_seen must be ISO-8601 with an offset"
                )
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a coverage ledger.")
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = args.path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ledger: {exc}", file=sys.stderr)
        return 1
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        print(f"ledger: invalid JSON ({exc.lineno}:{exc.colno})", file=sys.stderr)
        return 1
    problems = check_records(data)
    if problems:
        print("\n".join(problems))
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
