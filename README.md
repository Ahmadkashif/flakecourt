# flakecourt

Some tests fail at random, so people learn to rerun every failure, and real breaks slip through. flakecourt reads a test's past runs and says whether a failure is a real break, a flaky test, or not yet decided, and how many more reruns would settle it.

![The demo page](demo/screenshot.png)

## The finding worth keeping

On 101 tests known to be flaky, we asked: after one failure, how often do the reruns fail too, so that the flaky test looks like a real break?

| Failures in a row | Reruns in the same test order | Reruns in a shuffled order | Shuffled, judged by flakecourt |
|---|---|---|---|
| 2 | 10.8% | 1.4% | 0.4% |
| 3 | 7.8% | 0.1% | 0.02% |
| 5 | 7.3% | 0% | 0% |

The first two number columns use the usual rule: "it failed every time, so it is broken". Most of the gain comes from shuffling the order, not from the statistics. The statistics help most when you can only afford one rerun.

## Quick start

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/). No other packages.

```sh
uv run flakecourt demo                        # offline; writes demo/index.html
uv run flakecourt judge examples/history.csv  # exit code 1 if a test is broken now
uv run flakecourt cause examples/WorkerTest.java finishesInTime
uv run pytest
```

`judge` reads a CSV, oldest run first, with the columns `test`, `commit`, `outcome` (pass, fail or skip) and, if you have it, `order`: any name for the test order that run used.

## How it works

1. **Passed and failed on the same commit:** flaky. The code did not change, so something random did.
2. **Only failures since the last pass:** the test asks how likely that losing streak is if the test is just as flaky as before. The model is a beta-binomial. Its average is the test's past failure rate, and its spread allows failures to clump inside one build.
3. **Two or more failures and a chance below 0.01:** break. Otherwise it is undecided, and flakecourt says how many more failures would settle it.
4. **Every rerun used the same order:** no verdict. It asks for a shuffled order, because of the table above.

Past streaks judged to be breaks are left out of the test's flaky record.

`cause` reads the Java source of a test, looks for 27 yes/no signals such as `sleep` or a `HashMap`, and combines them with naive Bayes. No language model is used anywhere.

## Measured results

**Verdict.** Real data: failure rates recorded over 404,003 runs of 101 flaky tests in 19 projects, each on one commit in up to 33 test orders. We drew reruns and a 30-run history from those rates, 400 times per test, with a fixed seed. If a real break makes the test fail every time (an assumption, not data), flakecourt calls it a break 75% of the time after 2 failures, 94% after 3 and 98% after 5. The simple rule always calls it, so the price of fewer wrong calls is some extra reruns.

A standard test did worse. Asking "did the failure rate go up?" (Fisher's exact test) wrongly accused these flaky tests in about a quarter of cases with 3 runs, because one rare failure after thousands of passes looks significant. We dropped it.

**Cause.** 1,159 labelled Java tests. Project owners were split in two: signals were counted on 684 tests and scored once on the other 475.

| | Average over the 3 causes | Plain accuracy |
|---|---|---|
| flakecourt | 50.0% | 56.4% |
| Keyword rule | 47.8% | 62.9% |
| Always the most common cause | 33.3% | 61.7% |

This is weak. It barely beats a keyword rule on the fair average and loses on plain accuracy. It does worst on timing problems (35% found). Treat it as a hint about where to look first.

**Real build history.** The demo replays 18,911 runs of 10 okhttp test classes. Of 483 losing streaks it calls 367 flaky, 103 undecided and 13 breaks. These have no labels, so this is not an accuracy figure. SpdyConnectionTest gets 10 of the 13 breaks, yet it has a test on the published flaky list, so some of those are probably wrong.

## Limits

- "Flaky" does not mean harmless. A test that fails now and then may be catching a real race in your code. Read it before you mute it.
- A change that makes a test fail only sometimes will be called flaky.
- The rule assumes a test keeps the failure rate it had. Bad patches, such as a slow build server for a week, break that and can cause wrong "break" calls.
- The clumping setting (0.2) was chosen after trying 0.05 and 0.2 on the same 101 tests. Both gave similar results, but there was no separate test set for it.
- The 101 tests were picked by researchers because they fail at random. A third come from one project. Averaged by project, the 3-failure figures are 12.6% (same order) and 0.28% (shuffled).
- In the okhttp data, runs on one commit may use different machines or Java versions, so a pass and a fail there can have a cause other than chance.
- The cause guess works on Java only.

## Data

- [IDoFT, International Dataset of Flaky Tests](https://github.com/TestingResearchIllinois/idoft): labels and run counts. It has no licence file, so none of it is copied here.
- [RTPTorrent](https://zenodo.org/records/4046180), CC BY 4.0: the okhttp build history.

Details are in [DATA_LICENSES.md](DATA_LICENSES.md). To recompute the results:

```sh
uv run flakecourt fetch    # repeat until no test files are "left for next time"
uv run flakecourt score
```

`fetch` downloads about 60 MB and unpacks to about 350 MB in `data/`, which git ignores.

## Licence

MIT for the code.
