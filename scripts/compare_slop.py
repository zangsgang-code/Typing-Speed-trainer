"""Run the same scoring tests against the AI slop version and the engineered version.

    python -m scripts.compare_slop

Writes docs/slop-test-results.txt and docs/slop-comparison.json (used by /compare).
"""

import importlib.util
import io
import json
import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SLOP_PATH = os.path.join(BASE_DIR, "ai-slop", "scoring.py")
DOCS_DIR = os.path.join(BASE_DIR, "docs")


def load_slop():
    spec = importlib.util.spec_from_file_location("ai_slop_scoring", SLOP_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def engineered_score(target, typed, seconds):
    from trainer.typing_logic import evaluate

    result = evaluate(target, typed, seconds)
    return {"wpm": result.wpm, "accuracy": result.accuracy, "char_errors": dict(result.char_errors)}


def slop_score(target, typed, seconds):
    return load_slop().calculate_results(target, typed, seconds)


class ScoringContract(unittest.TestCase):
    """What a correct scorer must do. `score` is replaced for each version."""

    score = None
    passage = "the quick brown fox jumps over the lazy dog"

    def run_score(self, target, typed, seconds):
        return type(self).score(target, typed, seconds)

    def test_wpm_counts_five_characters_as_a_word(self):
        result = self.run_score(self.passage, self.passage, 60)
        self.assertAlmostEqual(result["wpm"], len(self.passage) / 5, delta=0.5)

    def test_mistakes_lower_the_speed(self):
        perfect = self.run_score(self.passage, self.passage, 30)
        sloppy = self.run_score(self.passage, self.passage.replace("o", "0"), 30)
        self.assertLess(sloppy["wpm"], perfect["wpm"])

    def test_accuracy_is_measured_per_character(self):
        result = self.run_score("hello world", "hellp world", 10)
        self.assertAlmostEqual(result["accuracy"], 10 / 11 * 100, delta=0.2)

    def test_zero_seconds_does_not_crash(self):
        result = self.run_score(self.passage, "the", 0)
        self.assertEqual(result["wpm"], 0)

    def test_partial_text_in_a_timed_test_is_fully_accurate(self):
        result = self.run_score(self.passage, "the quick", 6)
        self.assertEqual(result["accuracy"], 100.0)

    def test_extra_characters_past_the_passage_are_ignored(self):
        result = self.run_score("abc def", "abc defxyz", 6)
        self.assertEqual(result["accuracy"], 100.0)

    def test_line_breaks_count_as_spaces(self):
        result = self.run_score("abc def", "abc\ndef", 6)
        self.assertEqual(result["accuracy"], 100.0)

    def test_reports_which_characters_were_missed(self):
        result = self.run_score("hello", "hxllo", 5)
        self.assertIn("char_errors", result)
        self.assertEqual(result["char_errors"].get(("e", "x")), 1)

    def test_empty_input_does_not_crash(self):
        result = self.run_score(self.passage, "", 10)
        self.assertEqual(result["wpm"], 0)


def run_against(label, scorer, stream):
    suite_class = type(f"{label}Scoring", (ScoringContract,), {"score": staticmethod(scorer)})
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(suite_class)
    names = [test.id().split(".")[-1] for test in suite]
    stream.write(f"\n=== {label} version ===\n")
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    failed = {test.id().split(".")[-1] for test, _ in result.failures + result.errors}
    return {name: name not in failed for name in names}, result


def main():
    sys.path.insert(0, BASE_DIR)
    stream = io.StringIO()
    engineered, engineered_result = run_against("Engineered", engineered_score, stream)
    slop, slop_result = run_against("AISlop", slop_score, stream)
    rows = [
        {"test": name[len("test_"):].replace("_", " "), "engineered": engineered[name], "slop": slop[name]}
        for name in engineered
    ]
    summary = {
        "tests": len(rows),
        "engineered_passed": sum(row["engineered"] for row in rows),
        "slop_passed": sum(row["slop"] for row in rows),
        "rows": rows,
    }
    os.makedirs(DOCS_DIR, exist_ok=True)
    with open(os.path.join(DOCS_DIR, "slop-test-results.txt"), "w", encoding="utf-8") as handle:
        handle.write(stream.getvalue())
    with open(os.path.join(DOCS_DIR, "slop-comparison.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=2)
    print(f"Engineered: {summary['engineered_passed']}/{summary['tests']} passed")
    print(f"AI slop:    {summary['slop_passed']}/{summary['tests']} passed")
    for row in rows:
        print(f"  {'PASS' if row['engineered'] else 'FAIL'}  {'PASS' if row['slop'] else 'FAIL'}  {row['test']}")
    return 0 if engineered_result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
