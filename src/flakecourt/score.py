"""Score both parts against published labels. Needs `flakecourt fetch` first."""
from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from . import cause as C
from .data import labelled_tests
from .verdict import BREAK, judge

HISTORY = 30        # past runs given to the judge
REPEATS = 400
SEED = 20261230


def load_rates(root: Path) -> list[dict]:
    """Known flaky tests, each run thousands of times on one commit in many orders."""
    out = []
    with open(root / "idoft" / "tso-iso-rates.csv", newline="", encoding="utf-8") as f:
        for r in list(csv.reader(f))[1:]:
            fails, runs = ([int(x) for x in c.strip("()").split(";")] for c in r[4:6])
            if len(fails) == len(runs):
                out.append({"project": r[0].lower(), "test": r[3], "rate": [a / b for a, b in zip(fails, runs)],
                            "runs": sum(runs)})
    return out


def score_reruns(tests: list[dict], repeats: int = REPEATS) -> list[dict]:
    """After a flaky failure, how often do reruns make it look like a real break?

    The first failure lands in an order with chance proportional to how often the
    test failed there. Reruns use that same order or fresh random ones.
    """
    rng = random.Random(SEED)
    rows = []
    for shuffled in (False, True):
        for m in (1, 2, 3, 5):
            naive, ours = defaultdict(list), defaultdict(list)
            for t in tests:
                rate, n0, n1 = t["rate"], 0, 0
                for _ in range(repeats):
                    first = rng.choices(range(len(rate)), rate)[0]
                    others = [i for i in range(len(rate)) if i != first]
                    orders = [first] + [rng.choice(others) if shuffled else first for _ in range(m - 1)]
                    if not all(rng.random() < rate[o] for o in orders[1:]):
                        continue    # a pass on the same commit: flaky
                    n0 += 1
                    past = [(int(rng.random() < rng.choice(rate)), 1) for _ in range(HISTORY)]
                    n1 += judge(past, m, orders={str(o) for o in orders})[0] == BREAK
                naive[t["project"]].append(n0 / repeats)
                ours[t["project"]].append(n1 / repeats)
            row = {"order": "shuffled" if shuffled else "same", "failures": m}
            for name, d in (("all_fail_rule", naive), ("flakecourt", ours)):
                flat = [x for v in d.values() for x in v]
                row[name] = round(sum(flat) / len(flat), 4)
                row[name + "_by_project"] = round(sum(sum(v) / len(v) for v in d.values()) / len(d), 4)
            rows.append(row)
    return rows


def score_power(tests: list[dict], repeats: int = 100) -> dict[str, float]:
    """If the code really broke and always fails, how often is it called a break?"""
    rng = random.Random(SEED + 1)
    out = {}
    for m in (2, 3, 5):
        hits = 0
        for t in tests:
            for _ in range(repeats):
                past = [(int(rng.random() < rng.choice(t["rate"])), 1) for _ in range(HISTORY)]
                hits += judge(past, m, orders={str(i) for i in range(m)})[0] == BREAK
        out[str(m)] = round(hits / (repeats * len(tests)), 4)
    return out


def held_out(repo: str) -> bool:
    """Owners are split by hash, so no owner is on both sides."""
    owner = repo.lower().split("/")[0]
    return int(hashlib.sha256(owner.encode()).hexdigest(), 16) % 2 == 1


def keyword_rule(found: list[str]) -> str:
    if {"sleeps", "waits for something", "runs threads", "has a time limit"} & set(found):
        return "timing"
    return "state" if "class keeps static fields" in found else "order"


def _summary(truth: list[str], pred: list[str]) -> dict:
    pairs = Counter(zip(truth, pred))
    recall = {c: pairs[c, c] / truth.count(c) for c in C.CAUSES}
    return {"accuracy": round(sum(t == p for t, p in zip(truth, pred)) / len(truth), 3),
            "balanced_accuracy": round(sum(recall.values()) / len(recall), 3),
            "recall": {c: round(v, 3) for c, v in recall.items()},
            "table": {t: {p: pairs[t, p] for p in C.CAUSES} for t in C.CAUSES}}


def score_causes(root: Path) -> tuple[dict, dict]:
    train, test = [], []
    for t in labelled_tests(root):
        path = root / "src" / f"{t['key']}.java"
        if path.exists():
            found = C.signals(path.read_text(encoding="utf-8", errors="replace"), t["test"])
            if found is not None:
                (test if held_out(t["repo"]) else train).append((found, t["cause"]))
    weights = C.train(train)
    truth = [y for _, y in test]
    chances = [C.score(s, weights) for s, _ in test]
    pred = [max(c, key=c.get) for c in chances]
    common = Counter(y for _, y in train).most_common(1)[0][0]
    sure = [(t, p) for t, p, c in zip(truth, pred, chances) if max(c.values()) >= 0.7]
    sure_right = sum(t == p for t, p in sure)
    return weights, {
        "train_tests": len(train), "held_out_tests": len(test), "held_out_mix": dict(Counter(truth)),
        "flakecourt": _summary(truth, pred),
        "keyword_rule": _summary(truth, [keyword_rule(s) for s, _ in test]),
        "always_most_common": _summary(truth, [common] * len(truth)),
        "when_70_percent_sure": {"tests": len(sure), "accuracy": round(sure_right / len(sure), 3),
                                 "always_most_common": round(sum(t == common for t, _ in sure) / len(sure), 3)},
    }


def run(root: Path, bundled: Path) -> dict:
    tests = load_rates(root)
    weights, causes = score_causes(root)
    result = {
        "reruns": {"tests": len(tests), "projects": len({t["project"] for t in tests}),
                   "recorded_runs": sum(t["runs"] for t in tests), "history_runs": HISTORY,
                   "rows": score_reruns(tests), "real_break_called": score_power(tests)},
        "causes": causes,
    }
    (bundled / "cause_weights.json").write_text(json.dumps(weights, indent=1) + "\n")
    (bundled / "results.json").write_text(json.dumps(result, indent=1) + "\n")
    return result
