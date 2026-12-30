import random

import pytest

from flakecourt.verdict import ALPHA, BREAK, FLAKY, UNDECIDED, Run, clumping, fit, judge, replay, streak_probability

CLEAN = [(0, 1)] * 30


def runs(text, commit=None, order=None):
    return [Run(commit or f"c{i}", ch == "F", order(i) if order else "") for i, ch in enumerate(text)]


def test_streak_probability_matches_beta_binomial_worked_by_hand():
    # rate 0.2, rho 0.2 is Beta(0.8, 3.2): 0.8/4 * 1.8/5 * 2.8/6
    assert streak_probability(3, 0.2, 0.2) == pytest.approx(0.8 / 4 * 1.8 / 5 * 2.8 / 6)


def test_streak_probability_approaches_independent_runs_without_clumping():
    assert streak_probability(3, 0.3, 1e-7) == pytest.approx(0.027, rel=1e-4)


def test_streak_probability_agrees_with_simulation():
    rng = random.Random(1)
    hits = sum(all(rng.random() < p for _ in range(3)) for p in (rng.betavariate(0.8, 3.2) for _ in range(200_000)))
    assert hits / 200_000 == pytest.approx(streak_probability(3, 0.2, 0.2), rel=0.05)


def test_clumping_is_high_when_builds_fail_whole_and_low_when_mixed():
    assert clumping([(5, 5), (0, 5)] * 10) > 0.95
    assert clumping([(1, 5)] * 20) == 0


def test_clean_history_then_steady_failure_is_a_break():
    assert replay(runs("P" * 30 + "FFF"))[-1].verdict == BREAK


def test_one_failure_never_convicts_even_after_thousands_of_passes():
    assert judge([(0, 1)] * 5000, 1, orders=None)[0] == UNDECIDED


def test_pass_on_the_same_commit_means_flaky_however_long_the_streak():
    history = runs("P" * 50) + [Run("x", True)] * 9 + [Run("x", False)]
    last = replay(history)[-1]
    assert (last.verdict, last.fails) == (FLAKY, 9)


def test_same_streak_convicts_a_steady_test_but_not_a_flaky_one():
    assert judge(CLEAN, 3)[0] == BREAK
    assert judge([(1, 1), (0, 1)] * 15, 3)[0] == UNDECIDED


def test_reruns_in_one_order_are_not_enough():
    verdict, _, reason, _ = judge(CLEAN, 5, orders={"s1"})
    assert verdict == UNDECIDED and "shuffled" in reason
    assert judge(CLEAN, 5, orders={"s1", "s2"})[0] == BREAK


def test_past_break_is_not_counted_as_flakiness():
    # A long real break in the past must not make the next one look normal.
    assert [e.verdict for e in replay(runs("P" * 30 + "F" * 25 + "P" * 10 + "FFF"))] == [BREAK, BREAK]


def test_advice_on_more_runs_is_true():
    sessions = [(1, 1)] * 3 + [(0, 1)] * 27
    verdict, _, _, more = judge(sessions, 1)
    assert verdict == UNDECIDED and more
    assert judge(sessions, 1 + more)[0] == BREAK
    assert judge(sessions, more)[0] == UNDECIDED


def test_a_test_that_mostly_fails_is_left_to_a_person():
    verdict, _, reason, more = judge([(1, 1)] * 27 + [(0, 1)] * 3, 4)
    assert verdict == UNDECIDED and more is None and "cannot settle" in reason


def test_only_earlier_builds_are_used():
    base = runs("P" * 10 + "FF")
    assert replay(base)[0].p == replay(base + runs("PFPFPFPF"))[0].p


@pytest.mark.parametrize("rate", [0.02, 0.1, 0.3])
def test_false_breaks_stay_rare_on_simulated_flaky_tests(rate):
    # Synthetic, independent failures. Counts breaks among streaks of 2 or more.
    rng = random.Random(4)
    wrong = total = 0
    for _ in range(300):
        for e in replay(runs("".join("F" if rng.random() < rate else "P" for _ in range(150))))[1:]:
            total += 1
            wrong += e.verdict == BREAK
    assert total > 200 and wrong / total < 0.03


def test_fit_pulls_an_empty_history_to_the_prior():
    rate, rho = fit([])
    assert rate == 0.5 and rho == pytest.approx(0.2)
    assert ALPHA == 0.01
