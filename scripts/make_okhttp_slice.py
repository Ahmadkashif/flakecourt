"""Rebuild src/flakecourt/bundled/okhttp_runs.csv.gz from RTPTorrent (run `flakecourt fetch` first).

Keeps the 10 okhttp test classes with the most failing runs among those run at least
200 times. A job tested several commits when they were pushed together; the
alphabetically first hash stands for that group. Jobs without a commit are dropped.
"""
import csv
import gzip
import io
from collections import defaultdict

runs = defaultdict(dict)
with open("data/rtp/square@okhttp.csv", newline="") as f:
    for r in csv.DictReader(f):
        if int(r["count"]) > int(r["skipped"]):
            job, bad = int(r["travisJobId"]), int(r["failures"]) + int(r["errors"]) > 0
            runs[r["testName"]][job] = runs[r["testName"]].get(job, False) or bad
jobs = {j for c in runs.values() for j in c}
commit = {}
with open("data/rtp/tr_all_built_commits.csv") as f:
    next(f)
    for line in f:
        job, sha = line.strip().split(",")
        if int(job) in jobs:
            commit[int(job)] = min(sha, commit.get(int(job), sha))
kept = {t: {j: bad for j, bad in r.items() if j in commit} for t, r in runs.items()}
top = sorted((t for t in kept if len(kept[t]) >= 200), key=lambda t: (-sum(kept[t].values()), t))[:10]
text = io.StringIO()
out = csv.writer(text, lineterminator="\n")
out.writerow(["test", "commit", "outcome"])
for t in top:
    out.writerows([t, commit[j][:8], "F" if kept[t][j] else "P"] for j in sorted(kept[t]))
with open("src/flakecourt/bundled/okhttp_runs.csv.gz", "wb") as f:
    f.write(gzip.compress(text.getvalue().encode(), 9, mtime=0))
