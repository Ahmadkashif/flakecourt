"""Replay real CI history with the judge and draw the page."""
from __future__ import annotations

import html
import json
from collections import Counter
from importlib import resources
from pathlib import Path

from .history import bundled_okhttp
from .verdict import ALPHA, BREAK, FLAKY, PRIOR_RHO, UNDECIDED, replay


HEADS = ("Same order, simple rule", "Shuffled, simple rule", "Shuffled, flakecourt", "Real breaks caught by flakecourt")


def results() -> dict:
    return json.loads(resources.files("flakecourt.bundled").joinpath("results.json").read_text())


def pct(x: float) -> str:
    return "0%" if x == 0 else f"{x:.2%}" if x < 0.001 else f"{x:.1%}"


def _dots(share: float, label: str) -> str:
    n = round(share * 1000)
    cells = "".join(f'<rect x="{(i % 50) * 7}" y="{(i // 50) * 7}" width="5" height="5"{' class="hit"' if i < n else ""}/>' for i in range(1000))
    return f'<svg viewBox="0 0 348 138" role="img" aria-label="{html.escape(label)}">{cells}</svg>'


def _strip(runs, episodes) -> str:
    n = len(runs)
    marks = "".join(
        f'<rect class="{e.verdict}" x="{e.start / n * 1000:.1f}" width="{max(e.fails / n * 1000, 2.2):.1f}" '
        f'y="{ {FLAKY: 12, UNDECIDED: 6, BREAK: 0}[e.verdict]}" height="{ {FLAKY: 12, UNDECIDED: 18, BREAK: 24}[e.verdict]}"/>'
        for e in sorted(episodes, key=lambda e: e.verdict == BREAK))
    return f'<svg class="strip" viewBox="0 0 1000 24" preserveAspectRatio="none" aria-hidden="true">{marks}</svg>'


def run(out: Path) -> str:
    tests = bundled_okhttp()
    res = results()
    rr = res["reruns"]
    rate = {(r["order"], r["failures"]): r for r in rr["rows"]}
    same, mixed = rate["same", 3]["all_fail_rule"], rate["shuffled", 3]["all_fail_rule"]
    lines, rows, total = [], [], Counter()
    judged = {t: replay(r) for t, r in tests.items()}
    for name, runs in sorted(tests.items(), key=lambda kv: -sum(r.failed for r in kv[1])):
        c = Counter(e.verdict for e in judged[name])
        total += c
        failed = sum(r.failed for r in runs)
        short = name.rsplit(".", 1)[-1]
        lines.append(f"  {short:<26}{failed:>4} of {len(runs):>4} runs failed   flaky {c[FLAKY]:>3}   undecided {c[UNDECIDED]:>2}   break {c[BREAK]:>2}")
        rows.append(f'<li><div class="who"><b>{html.escape(short)}</b><span>{failed} of {len(runs):,} runs failed</span></div>{_strip(runs, judged[name])}'
                    f'<p><span class="k FLAKY">{c[FLAKY]} flaky</span><span class="k UNDECIDED">{c[UNDECIDED]} undecided</span><span class="k BREAK">{c[BREAK]} break</span></p></li>')
    n_runs = sum(map(len, tests.values()))
    cz = res["causes"]
    table = "".join(
        f'<tr><th scope="row">{m} in a row</th>' + "".join(f'<td data-l="{h}">{pct(v)}</td>' for h, v in zip(HEADS, (
            rate["same", m]["all_fail_rule"], rate["shuffled", m]["all_fail_rule"],
            rate["shuffled", m]["flakecourt"], rr["real_break_called"][str(m)]))) + "</tr>"
        for m in (2, 3, 5))
    page = resources.files("flakecourt.bundled").joinpath("page.html").read_text()
    for key, value in {
        "SAME": pct(same), "MIXED": pct(mixed), "DOTS_SAME": _dots(same, f"{pct(same)} of flaky failures look like a real break"),
        "DOTS_MIXED": _dots(mixed, f"{pct(mixed)} of flaky failures look like a real break"),
        "TESTS": str(rr["tests"]), "PROJECTS": str(rr["projects"]), "RUNS": f'{rr["recorded_runs"]:,}', "TABLE": table, "HEADS": "".join(f"<th>{h}</th>" for h in HEADS),
        "ROWS": "".join(rows), "NTESTS": str(len(tests)), "NRUNS": f"{n_runs:,}", "STREAKS": str(sum(total.values())),
        "NFLAKY": str(total[FLAKY]), "NUND": str(total[UNDECIDED]), "NBREAK": str(total[BREAK]),
        "ALPHA": str(ALPHA), "RHO": str(PRIOR_RHO),
        "HELD": str(cz["held_out_tests"]), "OURS": f'{cz["flakecourt"]["balanced_accuracy"]:.0%}',
        "KEY": f'{cz["keyword_rule"]["balanced_accuracy"]:.0%}', "COMMON": f'{cz["always_most_common"]["balanced_accuracy"]:.0%}',
    }.items():
        page = page.replace("{{" + key + "}}", value)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    return "\n".join([
        f"Real CI history: {len(tests)} okhttp test classes, {n_runs:,} runs (RTPTorrent, CC BY 4.0)", *lines, "",
        f"{sum(total.values())} losing streaks: {total[FLAKY]} flaky, {total[UNDECIDED]} undecided, {total[BREAK]} break", "",
        f"Recorded result on {rr['tests']} known flaky tests (IDoFT), 3 failures in a row:",
        f"  same order each time   {pct(same)} look like a real break",
        f"  shuffled order         {pct(mixed)} look like a real break", "", f"Page written to {out}"])
