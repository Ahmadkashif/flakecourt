from pathlib import Path

from flakecourt import cause

EXAMPLE = Path(__file__).parents[1] / "examples" / "WorkerTest.java"

TRICKY = '''
public class T {
  // Thread.sleep(100) and new HashMap() in a comment
  private static int counter = 0;
  private Object toCheck() { return call("}"); }
  @Test
  public void a() { String s = "http://x.y/{"; assertEquals(1, s.length()); }
  @Test
  public void ab() throws Exception { Thread.sleep(5); }
}
'''


def test_example_causes():
    text = EXAMPLE.read_text()
    chances, why = cause.guess(text, "finishesInTime")
    assert max(chances, key=chances.get) == "timing" and "sleeps" in why
    chances, _ = cause.guess(text, "printsItsFields")
    assert max(chances, key=chances.get) == "order"
    assert abs(sum(chances.values()) - 1) < 1e-9


def test_reads_only_the_named_method_and_ignores_comments_and_braces_in_strings():
    assert "sleeps" not in cause.signals(TRICKY, "a")
    assert "uses HashMap or HashSet" not in cause.signals(TRICKY, "a")
    assert "sleeps" in cause.signals(TRICKY, "ab")
    assert "class keeps static fields" in cause.signals(TRICKY, "a")


def test_unknown_method_gives_no_guess():
    assert cause.guess(TRICKY, "missing") is None


def test_training_counts_signals():
    w = cause.train([(["sleeps"], "timing")] * 8 + [([], "order")] * 8 + [([], "state")] * 8)
    assert w["timing"]["sleeps"] == 0.9 and w["order"]["sleeps"] == 0.1
