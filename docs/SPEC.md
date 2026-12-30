# Spec

**User:** a developer or build engineer who sees a failed test and must decide whether to stop the release or rerun.

## Acceptance criteria

1. Given a run history, each losing streak gets one verdict: break, flaky or undecided, with a reason and the probability behind it.
2. A test that passed and failed on the same commit is never called a break. A single failure is never called a break.
3. If every rerun used the same test order, no break is called and a shuffled rerun is requested.
4. When undecided, the tool says how many more failures would settle it, and that number is correct.
5. Wrong calls on published flaky tests are measured and compared with the rule "it failed every time".
6. The cause guess is scored on projects it has not seen and compared with a keyword rule and the most common cause.
7. The demo runs offline from a clean copy and writes one self-contained page.

## Out of scope

- Running or rerunning tests
- Muting tests automatically
- Telling a flaky test from a test that catches a real race
- Cause guesses for languages other than Java
