"""Read run histories: CSV with columns test, commit, outcome and optionally order."""
from __future__ import annotations

import csv
import gzip
from importlib import resources
from pathlib import Path
from typing import Iterable

from .verdict import Run

OUTCOMES = {"pass": False, "passed": False, "ok": False, "p": False,
            "fail": True, "failed": True, "error": True, "f": True}
SKIPS = {"skip", "skipped", "ignored", ""}


class HistoryError(ValueError):
    pass


def parse(lines: Iterable[str]) -> dict[str, list[Run]]:
    reader = csv.DictReader(lines)
    missing = {"test", "commit", "outcome"} - set(reader.fieldnames or ())
    if missing:
        raise HistoryError(f"missing column(s): {', '.join(sorted(missing))}")
    out: dict[str, list[Run]] = {}
    for row in reader:
        word = (row["outcome"] or "").strip().lower()
        if word in SKIPS:
            continue
        if word not in OUTCOMES:
            raise HistoryError(f"line {reader.line_num}: unknown outcome {row['outcome']!r}, use pass, fail or skip")
        if not row["test"] or not row["commit"]:
            raise HistoryError(f"line {reader.line_num}: test and commit are required")
        out.setdefault(row["test"], []).append(Run(row["commit"], OUTCOMES[word], (row.get("order") or "").strip()))
    return out


def read(path: Path) -> dict[str, list[Run]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return parse(f)


def bundled_okhttp() -> dict[str, list[Run]]:
    raw = resources.files("flakecourt.bundled").joinpath("okhttp_runs.csv.gz").read_bytes()
    return parse(gzip.decompress(raw).decode().splitlines())
