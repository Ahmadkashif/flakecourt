from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import cause, demo, history
from .verdict import BREAK, replay

BUNDLED = Path(__file__).parent / "bundled"


def cmd_judge(a) -> int:
    tests = history.read(a.csv)
    rows = []
    for name, runs in tests.items():
        episodes = replay(runs)
        if not episodes:
            continue
        last = episodes[-1]
        rows.append({"test": name, "failing_now": last.start + last.fails == len(runs), "runs": len(runs),
                     "failed": sum(r.failed for r in runs), "verdict": last.verdict, "p": last.p, "reason": last.reason,
                     "past_verdicts": [e.verdict for e in episodes[:-1]]})
    rows.sort(key=lambda r: (not r["failing_now"], r["verdict"] != BREAK, r["test"]))
    if a.json:
        print(json.dumps(rows, indent=1))
    else:
        for r in rows:
            print(f"{r['verdict']:<10}{r['test']}  ({r['failed']} of {r['runs']} runs failed, {'failing now' if r['failing_now'] else 'passing now'})")
            print(f"{'':<10}{r['reason']}")
        print(f"{len(tests)} tests read, {len(rows)} with failures.")
    return 1 if any(r["failing_now"] and r["verdict"] == BREAK for r in rows) else 0


def cmd_cause(a) -> int:
    got = cause.guess(a.java.read_text(encoding="utf-8", errors="replace"), a.test)
    if got is None:
        print(f"No test method called {a.test} in {a.java}", file=sys.stderr)
        return 2
    chances, why = got
    for c in sorted(chances, key=chances.get, reverse=True):
        print(f"{chances[c]:>4.0%}  {cause.CAUSES[c]}")
    print("Seen in the code:", ", ".join(why) or "nothing telling")
    print("This is a weak hint: on projects it had not seen, the top guess was right about half the time.")
    return 0


def cmd_fetch(a) -> int:
    from . import data
    data.fetch_tables(a.data)
    print("Tables are in", a.data)
    for k, n in data.fetch_sources(a.data, a.seconds).items():
        print(f"  test files {k}: {n}")
    return 0


def cmd_score(a) -> int:
    from . import score
    print(json.dumps(score.run(a.data, BUNDLED), indent=1))
    return 0


def cmd_demo(a) -> int:
    print(demo.run(a.out))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="flakecourt", description="Tell random test failures from real breaks.")
    sub = p.add_subparsers(required=True)
    s = sub.add_parser("judge", help="judge a run history; exit code 1 if a test is broken now")
    s.add_argument("csv", type=Path)
    s.add_argument("--json", action="store_true")
    s.set_defaults(run=cmd_judge)
    s = sub.add_parser("cause", help="guess why a Java test is flaky from its source")
    s.add_argument("java", type=Path)
    s.add_argument("test", help="test method name")
    s.set_defaults(run=cmd_cause)
    s = sub.add_parser("demo", help="replay real CI history and write demo/index.html (offline)")
    s.add_argument("--out", type=Path, default=Path("demo/index.html"))
    s.set_defaults(run=cmd_demo)
    s = sub.add_parser("fetch", help="download the public data used by score")
    s.add_argument("--data", type=Path, default=Path("data"))
    s.add_argument("--seconds", type=float, default=50, help="time to spend on test files before stopping")
    s.set_defaults(run=cmd_fetch)
    s = sub.add_parser("score", help="recompute the published results from downloaded data")
    s.add_argument("--data", type=Path, default=Path("data"))
    s.set_defaults(run=cmd_score)
    a = p.parse_args(argv)
    try:
        return a.run(a)
    except (OSError, history.HistoryError) as e:
        print(f"flakecourt: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
