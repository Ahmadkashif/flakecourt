# Status: done

- Tests in a clean copy: `32 passed, 1 skipped` (the skipped one recomputes the published numbers and needs the downloaded data). With the data: `33 passed`.
- Demo: `uv run flakecourt demo`, offline, under 1 second.

| Criterion | Evidence |
|---|---|
| 1. One verdict per losing streak, with reason and probability | `test_judge_example_and_exit_code`, `test_streak_probability_*` |
| 2. Pass and fail on one commit, or a single failure, is never a break | `test_pass_on_the_same_commit_means_flaky_however_long_the_streak`, `test_one_failure_never_convicts_even_after_thousands_of_passes` |
| 3. Same-order reruns never convict | `test_reruns_in_one_order_are_not_enough` |
| 4. Advice on further reruns is correct | `test_advice_on_more_runs_is_true` |
| 5. Wrong calls on published flaky tests against the simple rule | `results.json`, `test_recorded_results_can_be_recomputed`: 0.4% against 1.4% after 2 shuffled failures, 0.02% against 0.1% after 3 |
| 6. Cause guess on unseen projects against two baselines | `results.json`: 50.0% balanced, keyword rule 47.8%, most common cause 33.3% |
| 7. Offline demo, one self-contained page | `test_demo_works_offline_and_page_is_self_contained`, clean-copy run |

## Known gaps

- The cause guess is weak, and loses to the keyword rule on plain accuracy.
- No labelled real breaks were available. The share of real breaks caught assumes a broken test fails every time.
- Failures that come in bad patches can cause wrong "break" calls.
- `flakecourt fetch` is slow (minutes), because it reads parts of a large archive and fetches test files gently.
