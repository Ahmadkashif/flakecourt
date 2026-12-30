"""The statistical test, and the replay of a test's run history.

Question: a test has failed m times in a row since it last passed. If it were
only flaky, behaving as it has before, how likely is a losing streak that long?

The model is a beta-binomial. Its mean is the test's past failure rate. Its
spread (rho) allows failures to clump inside one build, which real flaky tests do.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

ALPHA = 0.01        # call a break only below this probability
MIN_FAILS = 2       # one failure alone never convicts
PRIOR_RHO = 0.2     # assumed clumping before there is evidence
PRIOR_WEIGHT = 2    # how many builds that assumption is worth

BREAK, FLAKY, UNDECIDED = "BREAK", "FLAKY", "UNDECIDED"


@dataclass(frozen=True)
class Run:
    commit: str
    failed: bool
    order: str = ""     # identifier of the test order used, if known


@dataclass(frozen=True)
class Episode:
    start: int          # index of the first failure in the run list
    fails: int          # failures in a row
    verdict: str
    p: float | None     # chance of the streak if the test is only flaky
    reason: str
    more_runs: int | None = None    # further failures needed to call a break


def clumping(sessions: list[tuple[int, int]]) -> float:
    """Moment estimate of within-build correlation from (failures, runs) pairs."""
    total = sum(n for _, n in sessions)
    k = len(sessions)
    fails = sum(f for f, _ in sessions)
    if k < 2 or total <= k or fails in (0, total):
        return 0.0
    mean = fails / total
    size = (total - sum(n * n for _, n in sessions) / total) / (k - 1)
    between = sum(n * (f / n - mean) ** 2 for f, n in sessions) / (k - 1)
    within = sum(f * (1 - f / n) for f, n in sessions) / (total - k)
    spread = between + (size - 1) * within
    return max(0.0, (between - within) / spread) if spread > 0 else 0.0


def fit(sessions: list[tuple[int, int]]) -> tuple[float, float]:
    """Failure rate and clumping for a test, pulled towards the priors."""
    fails = sum(f for f, _ in sessions)
    total = sum(n for _, n in sessions)
    rate = (fails + 0.5) / (total + 1)
    multi = [s for s in sessions if s[1] > 1]
    rho = (len(multi) * clumping(multi) + PRIOR_WEIGHT * PRIOR_RHO) / (len(multi) + PRIOR_WEIGHT)
    return rate, min(max(rho, 1e-4), 0.95)


def streak_probability(fails: int, rate: float, rho: float) -> float:
    """Chance that `fails` runs in a row all fail for a test that is only flaky."""
    size = (1 - rho) / rho
    p = 1.0
    for i in range(fails):
        p *= (rate * size + i) / (size + i)
    return p


def runs_needed(rate: float, rho: float, limit: int = 20) -> int | None:
    for m in range(MIN_FAILS, limit + 1):
        if streak_probability(m, rate, rho) < ALPHA:
            return m
    return None


def judge(sessions: list[tuple[int, int]], fails: int, *, passed_same_commit: bool = False,
          orders: set[str] | None = None) -> tuple[str, float | None, str, int | None]:
    """Verdict on `fails` failures in a row, given earlier (failures, runs) per build."""
    if passed_same_commit:
        return FLAKY, None, "It both passed and failed on the same commit.", None
    rate, rho = fit(sessions)
    p = streak_probability(fails, rate, rho)
    known = {o for o in orders or () if o}
    if fails >= MIN_FAILS and len(known) == 1:
        return UNDECIDED, p, "Every rerun used the same test order, so an order problem would look the same. Rerun in a shuffled order.", None
    if fails >= MIN_FAILS and p < ALPHA:
        return BREAK, p, f"{fails} failures in a row and no pass. A test this flaky does that with probability {p:.2g}.", None
    need = runs_needed(rate, rho)
    if need is None or need <= fails:
        return UNDECIDED, p, "It has failed so often before that reruns cannot settle this. Read the failure.", None
    more = need - fails
    return UNDECIDED, p, f"Not enough evidence. Rerun in a shuffled order: any pass means flaky, {more} more failure{'s' if more > 1 else ''} means break.", more


def replay(runs: list[Run]) -> list[Episode]:
    """Judge every losing streak in order, using only builds before that streak.

    Passes on the same commit count whenever they happened, since code that both
    passes and fails unchanged is the definition of flaky. Streaks already judged
    to be breaks are left out of the test's flaky history.
    """
    passed = {r.commit for r in runs if not r.failed}
    out: list[Episode] = []
    history: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    i = 0
    while i < len(runs):
        if not runs[i].failed:
            history[runs[i].commit][1] += 1
            i += 1
            continue
        j = i
        while j < len(runs) and runs[j].failed:
            j += 1
        streak = runs[i:j]
        verdict, p, why, more = judge(
            [(f, n) for f, n in history.values()], len(streak),
            passed_same_commit=any(r.commit in passed for r in streak),
            orders={r.order for r in streak} if all(r.order for r in streak) else None)
        out.append(Episode(i, len(streak), verdict, p, why, more))
        if verdict != BREAK:
            for r in streak:
                history[r.commit][0] += 1
                history[r.commit][1] += 1
        i = j
    return out
