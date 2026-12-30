import json
import re
import socket
from pathlib import Path

import pytest

from flakecourt import cli, score
from flakecourt.data import labelled_tests
from flakecourt.demo import results
from flakecourt.history import HistoryError, bundled_okhttp, parse

ROOT = Path(__file__).parents[1]


def test_judge_example_and_exit_code(capsys):
    assert cli.main(["judge", str(ROOT / "examples/history.csv"), "--json"]) == 1
    got = {r["test"]: r["verdict"] for r in json.loads(capsys.readouterr().out)}
    assert got == {"CheckoutTest.total": "BREAK", "UploadTest.retries": "FLAKY", "CacheTest.evicts": "UNDECIDED"}


def test_exit_code_is_zero_once_the_break_is_fixed(tmp_path, capsys):
    f = tmp_path / "h.csv"
    f.write_text("test,commit,outcome\n" + "t,a,pass\n" * 20 + "t,b,fail\nt,b,fail\nt,c,pass\n")
    assert cli.main(["judge", str(f)]) == 0
    assert "passing now" in capsys.readouterr().out


@pytest.mark.parametrize("text", ["test,commit\na,b\n", "test,commit,outcome\na,b,maybe\n", "test,commit,outcome\na,,pass\n"])
def test_bad_history_is_refused(text, tmp_path, capsys):
    with pytest.raises(HistoryError):
        parse(text.splitlines())
    f = tmp_path / "bad.csv"
    f.write_text(text)
    assert cli.main(["judge", str(f)]) == 2
    assert "flakecourt:" in capsys.readouterr().err


def test_skipped_runs_are_not_passes():
    assert parse(["test,commit,outcome", "a,b,skipped", "a,b,fail"])["a"][0].failed


def test_demo_works_offline_and_page_is_self_contained(tmp_path, monkeypatch, capsys):
    def refuse(*a, **k):
        raise AssertionError("the demo tried to use the network")
    monkeypatch.setattr(socket, "socket", refuse)
    out = tmp_path / "index.html"
    assert cli.main(["demo", "--out", str(out)]) == 0
    page = out.read_text()
    assert "{{" not in page
    assert not re.search(r"(src|href)=|https?://|@import", page)
    assert "7.8%" in capsys.readouterr().out


def test_bundled_history_is_real_size():
    tests = bundled_okhttp()
    assert len(tests) == 10 and sum(map(len, tests.values())) == 18911


def test_owners_never_cross_the_split():
    assert score.held_out("Apache/dubbo") == score.held_out("apache/hbase")


def test_rerun_score_on_two_known_extremes():
    # One test fails only in one order of ten. One fails half the time in any order.
    tests = [{"project": "p", "test": "a", "rate": [1.0] + [0.0] * 9, "runs": 1},
             {"project": "q", "test": "b", "rate": [0.5] * 10, "runs": 1}]
    rows = {(r["order"], r["failures"]): r for r in score.score_reruns(tests, repeats=2000)}
    assert abs(rows["same", 3]["all_fail_rule"] - (1 + 0.25) / 2) < 0.02
    assert abs(rows["shuffled", 3]["all_fail_rule"] - 0.25 / 2) < 0.02
    assert rows["same", 3]["flakecourt"] == 0


def test_published_results_beat_or_admit_the_baselines():
    r = results()
    for row in r["reruns"]["rows"]:
        assert row["flakecourt"] <= row["all_fail_rule"]
    c = r["causes"]
    assert c["flakecourt"]["balanced_accuracy"] > c["always_most_common"]["balanced_accuracy"]


@pytest.mark.skipif(not (ROOT / "data/idoft/pr-data.csv").exists(), reason="public data not downloaded")
def test_recorded_results_can_be_recomputed():
    tests = score.load_rates(ROOT / "data")
    assert score.score_reruns(tests) == results()["reruns"]["rows"]
    assert len(labelled_tests(ROOT / "data")) == 1444
