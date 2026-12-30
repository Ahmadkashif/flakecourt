"""Download the public data used by the score. Nothing here is needed for the demo."""
from __future__ import annotations

import csv
import hashlib
import io
import re
import shutil
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

IDOFT_SHA = "4903dc9233eead4e4191c66f9ed0b14eea091052"
IDOFT = f"https://raw.githubusercontent.com/TestingResearchIllinois/idoft/{IDOFT_SHA}/"
IDOFT_FILES = ("pr-data.csv", "gr-data.csv", "tso-iso-rates.csv")
RTP = "https://zenodo.org/api/records/4046180/files/rtp-torrent-v11.zip/content"
RTP_FILES = ("rtp-torrent/square@okhttp/square@okhttp.csv", "rtp-torrent/tr_all_built_commits.csv")
AGENT = {"User-Agent": "research-downloader/1.0"}

CAUSE_OF = {  # published IDoFT category: cause used here
    "ID": "order",
    "OD": "state", "OD-Vic": "state", "OD-Brit": "state", "NIO": "state",
    "TD": "timing", "NOD": "timing", "NDOD": "timing", "NDOI": "timing", "NDOD;TD": "timing",
}


class _Remote(io.RawIOBase):
    """Read parts of a remote file, so a 5 GB archive need not be downloaded."""

    def __init__(self, url: str):
        self.url, self.pos = url, 0
        with self._get(0, 0) as r:
            self.size = int(r.headers["Content-Range"].split("/")[1])

    def _get(self, a: int, b: int):
        return urllib.request.urlopen(
            urllib.request.Request(self.url, headers={**AGENT, "Range": f"bytes={a}-{b}"}), timeout=60)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = offset + (0, self.pos, self.size)[whence]
        return self.pos

    def readinto(self, buf):
        if self.pos >= self.size:
            return 0
        with self._get(self.pos, min(self.pos + len(buf), self.size) - 1) as r:
            data = r.read()
        buf[:len(data)] = data
        self.pos += len(data)
        return len(data)


def fetch_tables(root: Path) -> None:
    (root / "idoft").mkdir(parents=True, exist_ok=True)
    (root / "rtp").mkdir(exist_ok=True)
    for name in IDOFT_FILES:
        target = root / "idoft" / name
        if not target.exists():
            with urllib.request.urlopen(urllib.request.Request(IDOFT + name, headers=AGENT), timeout=60) as r:
                target.write_bytes(r.read())
    missing = [n for n in RTP_FILES if not (root / "rtp" / Path(n).name).exists()]
    if missing:
        archive = zipfile.ZipFile(io.BufferedReader(_Remote(RTP), 4 << 20))
        for n in missing:
            part = root / "rtp" / (Path(n).name + ".part")
            with archive.open(n) as a, open(part, "wb") as b:
                shutil.copyfileobj(a, b)
            part.rename(part.with_suffix(""))


def labelled_tests(root: Path) -> list[dict]:
    """A fixed sample of labelled tests: one per file, at most 3 or 8 per project and cause."""
    rows = []
    for name in ("pr-data.csv", "gr-data.csv"):
        with open(root / "idoft" / name, newline="", encoding="utf-8") as f:
            for r in list(csv.reader(f))[1:]:
                if r[4] in CAUSE_OF and re.fullmatch(r"[\w.$]+", r[3]):
                    rows.append(r)
    rows.sort(key=lambda r: hashlib.sha256((r[0] + r[3]).encode()).hexdigest())
    taken, files, out = Counter(), set(), []
    for url, sha, module, full, category, *_ in rows:
        cause = CAUSE_OF[category]
        outer, method = full.rsplit(".", 1)
        outer = outer.split("$")[0]
        group, file = (url.lower(), cause), (url, sha, module, outer)
        if file in files or taken[group] >= (3 if cause == "order" else 8):
            continue
        files.add(file)
        taken[group] += 1
        repo = url.removeprefix("https://github.com/")
        out.append({"repo": repo, "sha": sha, "module": module, "cls": outer, "test": method, "cause": cause,
                    "key": hashlib.sha256("|".join((repo, sha, module, outer)).encode()).hexdigest()[:20]})
    return out


def fetch_sources(root: Path, seconds: float) -> Counter:
    """Fetch test files from GitHub, slowly. Stops after `seconds`; run again to continue."""
    folder, start = root / "src", time.monotonic()
    folder.mkdir(parents=True, exist_ok=True)

    def one(t: dict) -> str:
        path = folder / f"{t['key']}.java"
        if path.exists() or path.with_suffix(".miss").exists():
            return "already here"
        if time.monotonic() - start > seconds:
            return "left for next time"
        module = "" if t["module"] in (".", "") else t["module"].strip("/") + "/"
        for base in ("src/test/java/", "src/it/java/", "test/"):
            url = f"https://raw.githubusercontent.com/{t['repo']}/{t['sha']}/{module}{base}{t['cls'].replace('.', '/')}.java"
            time.sleep(0.4)
            try:
                with urllib.request.urlopen(urllib.request.Request(url.replace(" ", "%20"), headers=AGENT), timeout=20) as r:
                    path.write_bytes(r.read())
                return "fetched"
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    return f"error {e.code}"
            except (urllib.error.URLError, TimeoutError):
                return "network error"
        path.with_suffix(".miss").touch()
        return "not found"

    with ThreadPoolExecutor(6) as pool:
        return Counter(pool.map(one, labelled_tests(root)))
