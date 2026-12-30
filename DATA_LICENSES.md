# Data sources

| Data | Source | Licence or terms | Fetched | In this repo? |
|---|---|---|---|---|
| IDoFT: `pr-data.csv`, `gr-data.csv`, `tso-iso-rates.csv` | https://github.com/TestingResearchIllinois/idoft, commit `4903dc9233eead4e4191c66f9ed0b14eea091052` | No licence file and none reported by GitHub. The readme says: "If you use the dataset, please cite this website and our original dataset" | 2026-12-30 | No. Only our own totals and scores |
| RTPTorrent v1.1: okhttp results and the job to commit table | https://zenodo.org/records/4046180 | Creative Commons Attribution 4.0 (`cc-by-4.0` on the Zenodo record) | 2026-12-30 | Yes, a changed extract: `src/flakecourt/bundled/okhttp_runs.csv.gz` |
| Java test files named by IDoFT | raw.githubusercontent.com, at the commit IDoFT lists | Each project's own licence | 2026-12-30 | No. Only signal frequencies, in `cause_weights.json` |

The MIT licence covers our code, not this data.

## Changes made to RTPTorrent

Kept 10 okhttp test classes. Each run was reduced to pass or fail, commit hashes were cut to 8 characters, and runs without a commit were dropped. `scripts/make_okhttp_slice.py` does this.

## Citations

- Wing Lam. International Dataset of Flaky Tests (IDoFT), 2020. http://mir.cs.illinois.edu/flakytests
- Wing Lam, Reed Oei, August Shi, Darko Marinov, Tao Xie. iDFlakies: A framework for detecting and partially classifying flaky tests. ICST 2019.
- Toni Mattis, Patrick Rein, Falco Dürsch, Robert Hirschfeld. RTPTorrent: An Open-source Dataset for Evaluating Regression Test Prioritization. MSR 2020. https://doi.org/10.1145/3379597.3387458
