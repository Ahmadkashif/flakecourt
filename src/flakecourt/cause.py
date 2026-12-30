"""Guess why a Java test is flaky from its source code.

Yes/no signals are read from the test, then combined with naive Bayes. The
weights were counted on labelled tests from one set of projects and scored on
others (see README). No language model is used.
"""
from __future__ import annotations

import json
import math
import re
from importlib import resources

CAUSES = {
    "order": "Unordered data: relies on an order that Java does not promise",
    "state": "Shared state: another test, or its own first run, leaves something behind",
    "timing": "Timing: threads, waiting or the clock",
}

SIGNALS = {  # name: pattern, searched in the test method and its set-up
    "sleeps": r"\bsleep\s*\(",
    "waits for something": r"\bawait\w*\s*\(|\.join\s*\(\s*\d|CountDownLatch|CyclicBarrier|Semaphore|waitFor|waitUntil|eventually",
    "runs threads": r"\bnew Thread\b|Executor|Runnable|Callable|CompletableFuture|\bFuture<|\.submit\s*\(|parallel",
    "has a time limit": r"timeout\s*=|TimeUnit|Duration\.of|setTimeout|assertTimeout",
    "reads the clock": r"currentTimeMillis|nanoTime|Instant\.now|LocalDate(Time)?\.now|new Date\(\)|Calendar\.getInstance",
    "opens a network connection": r"Socket|localhost|127\.0\.0\.1|HttpClient|HttpURLConnection|\bPort\b|MockWebServer|\.connect\s*\(",
    "starts a server or client": r"\b\w*(server|client|broker|container)\w*\.(start|run|stop|close)\s*\(",
    "uses HashMap or HashSet": r"\bHash(Map|Set)\b|Collectors\.to(Set|Map)|\bSet<|\bMap<",
    "compares text built by toString": r"\.toString\s*\(\s*\)",
    "compares JSON or XML text": r"(?i)json|xml|writeValueAsString|gson|serializ",
    "compares a quoted structure": r'"[^"\n]*(\{|\[|&|<\w+)[^"\n]*"',
    "uses reflection": r"getDeclared(Fields|Methods|Constructors)|getMethods\s*\(|getFields\s*\(|\.getClass\(\)\.get",
    "indexes a collection": r"\.get\s*\(\s*\d+\s*\)|\.iterator\s*\(\)|\[\s*\d+\s*\]",
    "checks a query or SQL text": r"(?i)\bselect\b.+\bfrom\b|\bsql\b|query",
    "sets a system property": r"System\.(set|clear)Propert|Locale\.setDefault|TimeZone\.setDefault",
    "uses a singleton": r"getInstance\s*\(|INSTANCE\b|\.getDefault\s*\(",
    "changes a static member": r"\b[A-Z]\w+\.(set|add|register|clear|reset|put|init|remove|delete)\w*\s*\(",
    "touches files": r"\bnew File\s*\(|Files\.|FileWriter|FileOutputStream|TemporaryFolder|createTempFile|\.delete\s*\(\)",
    "uses a database": r"(?i)repository|dao\b|jdbc|entitymanager|mapper\.|session\.",
    "counts or checks size": r"assertEquals\s*\(\s*\d+|\.size\s*\(\)|hasSize",
    "uses mocks": r"\bmock\s*\(|\bverify\s*\(|\bwhen\s*\(",
    "expects null or missing": r"assertNull|assertFalse|isNull\s*\(|isEmpty\s*\(",
}
FILE_SIGNALS = {  # searched in the whole file
    "class keeps static fields": r"(?m)^\s*(private|public|protected)?\s*static\s+(?!final|class|void|\w+\s+class)[\w<>\[\], ?]+\s+\w+\s*(=|;)",
    "class fixes the method order": r"@FixMethodOrder|@TestMethodOrder|@Order\b",
    "class has one-time set-up": r"@BeforeClass|@BeforeAll",
    "class resets after each test": r"@After\b|@AfterEach|void tearDown",
    "starts an application context": r"SpringRunner|SpringJUnit|@SpringBootTest|@ContextConfiguration",
}
_COMMENT = re.compile(r'"(?:\\.|[^"\\\n])*"|/\*.*?\*/|//[^\n]*', re.S)


def strip_comments(source: str) -> str:
    return _COMMENT.sub(lambda m: m.group(0) if m.group(0).startswith('"') else " ", source)


def _block(code: str, start: int) -> str:
    """Text from start to the brace that closes the first block after it."""
    depth, i, quote = 0, start, ""
    while i < len(code):
        ch = code[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return code[start:i + 1]
        elif ch == ";" and depth == 0:
            return ""
        i += 1
    return code[start:]


def method_source(source: str, name: str) -> str | None:
    """The named test plus any @Before or setUp method, without comments."""
    code = strip_comments(source)
    for m in re.finditer(rf"[\w>\]]\s+{re.escape(name)}\s*\([^)]*\)\s*(?:throws[\w\s,.]+)?\{{", code):
        head = code.rfind("}", 0, m.start())
        head = max(head, code.rfind(";", 0, m.start()), 0)
        parts = [code[head:m.start()] + _block(code, m.start())]
        for s in re.finditer(r"@Before(?:Each)?\b[^{;]*\{|void\s+setUp\s*\([^{;]*\{", code):
            parts.append(_block(code, s.start()))
        return "\n".join(parts)
    return None


def signals(source: str, test: str) -> list[str] | None:
    """Names of the signals found, or None if the test is not in the source."""
    body = method_source(source, test)
    if body is None:
        return None
    code = strip_comments(source)
    found = [n for n, p in SIGNALS.items() if re.search(p, body)]
    return found + [n for n, p in FILE_SIGNALS.items() if re.search(p, code)]


def train(rows: list[tuple[list[str], str]]) -> dict:
    """Count how often each signal appears per cause."""
    names = [*SIGNALS, *FILE_SIGNALS]
    size = {c: sum(1 for _, y in rows if y == c) for c in CAUSES}
    return {c: {n: round((sum(1 for s, y in rows if y == c and n in s) + 1) / (size[c] + 2), 4)
                for n in names} for c in CAUSES}


def score(found: list[str], weights: dict) -> dict[str, float]:
    """Chance of each cause, treating all three as equally likely beforehand."""
    have = set(found)
    logs = {c: sum(math.log(p if n in have else 1 - p) for n, p in w.items()) for c, w in weights.items()}
    top = max(logs.values())
    odds = {c: math.exp(v - top) for c, v in logs.items()}
    return {c: v / sum(odds.values()) for c, v in odds.items()}


def load_weights() -> dict:
    return json.loads(resources.files("flakecourt.bundled").joinpath("cause_weights.json").read_text())


def guess(source: str, test: str, weights: dict | None = None) -> tuple[dict[str, float], list[str]] | None:
    """Cause chances, and the signals that spoke most for the top cause."""
    found = signals(source, test)
    if found is None:
        return None
    w = weights or load_weights()
    chances = score(found, w)
    best = max(chances, key=chances.get)
    pull = {n: math.log(w[best][n] / max(w[c][n] for c in w if c != best)) for n in found}
    return chances, [n for n in sorted(pull, key=pull.get, reverse=True) if pull[n] > 0][:4]
