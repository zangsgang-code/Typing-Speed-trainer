"""Unit tests for the Passage and PipelineReport classes."""

import json
import os
import tempfile
import unittest

from models import LEVELS, Passage, PipelineReport, StageReport
from models.passage import BEGINNER_MAX_SCORE, INTERMEDIATE_MAX_SCORE


class PassageTests(unittest.TestCase):
    def setUp(self):
        self.passage = Passage("Drill", "Hello, World! 42 cats.", level="beginner", row_number=3)

    def test_constructor_sets_attributes(self):
        self.assertEqual(self.passage.title, "Drill")
        self.assertEqual(self.passage.level, "beginner")
        self.assertEqual(self.passage.source, "csv")
        self.assertEqual(self.passage.row_number, 3)
        self.assertIsNone(self.passage.difficulty)

    def test_content_is_private(self):
        self.assertEqual(self.passage.content, "Hello, World! 42 cats.")
        self.assertFalse(hasattr(self.passage, "__content"))
        self.assertEqual(self.passage._Passage__content, "Hello, World! 42 cats.")
        with self.assertRaises(AttributeError):
            self.passage.content = "changed"

    def test_replace_content_checks_the_value(self):
        self.passage.replace_content("New text")
        self.assertEqual(self.passage.content, "New text")
        for bad in ("", "   ", None, 5):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    self.passage.replace_content(bad)

    def test_content_must_be_text(self):
        with self.assertRaises(TypeError):
            Passage("Bad", None)

    def test_text_statistics(self):
        self.assertEqual(self.passage.words(), ["Hello,", "World!", "42", "cats."])
        self.assertEqual(self.passage.word_count(), 4)
        self.assertEqual(self.passage.average_word_length(), (5 + 5 + 2 + 4) / 4)
        self.assertAlmostEqual(self.passage.symbol_ratio(), 5 / 22)
        self.assertAlmostEqual(self.passage.capital_ratio(), 2 / 14)

    def test_statistics_of_blank_text_are_zero(self):
        blank = Passage("Blank", "")
        self.assertEqual(blank.average_word_length(), 0.0)
        self.assertEqual(blank.symbol_ratio(), 0.0)
        self.assertEqual(blank.capital_ratio(), 0.0)
        self.assertEqual(blank.compute_difficulty(), 0.0)

    def test_difficulty_formula(self):
        text = Passage("Words", "abcd efgh")
        expected = (4 - 3) * 9 + 0 + 0 + 2 ** 0.5 * 2.5
        self.assertEqual(text.compute_difficulty(), round(expected, 1))
        self.assertEqual(text._difficulty, round(expected, 1))

    def test_suggested_level_boundaries(self):
        cases = [
            (BEGINNER_MAX_SCORE, "beginner"),
            (BEGINNER_MAX_SCORE + 0.1, "intermediate"),
            (INTERMEDIATE_MAX_SCORE, "intermediate"),
            (INTERMEDIATE_MAX_SCORE + 0.1, "advanced"),
        ]
        for score, level in cases:
            with self.subTest(score=score):
                self.passage._difficulty = score
                self.assertEqual(self.passage.suggested_level(), level)
        self.assertIn(self.passage.suggested_level(), LEVELS)

    def test_suggested_level_computes_difficulty_when_needed(self):
        fresh = Passage("Fresh", "the cat sat on the mat")
        self.assertEqual(fresh.suggested_level(), "beginner")
        self.assertIsNotNone(fresh.difficulty)

    def test_fingerprint_ignores_case_and_punctuation(self):
        other = Passage("Other", "hello world 42 CATS")
        self.assertEqual(self.passage.fingerprint(), other.fingerprint())
        self.assertEqual(self.passage.word_tuple(), ("hello", "world", "42", "cats"))

    def test_to_record_and_repr(self):
        self.passage.compute_difficulty()
        record = self.passage.to_record()
        self.assertEqual(set(record), {"title", "level", "content", "source", "attribution", "difficulty"})
        self.assertEqual(record["difficulty"], self.passage.difficulty)
        self.assertEqual(repr(self.passage), "Passage(title='Drill', level='beginner', words=4)")


class PipelineReportTests(unittest.TestCase):
    def make_report(self, store_status="done"):
        report = PipelineReport("CSV: test.csv")
        report.add(StageReport("Acquire", "done", 0, 5))
        report.add(StageReport("Validate", "done", 5, 4, rejected=[{"stage": "Validate", "row": 3, "title": "", "reason": "x"}]))
        report.add(StageReport("Store", store_status, 4, 4))
        return report

    def test_totals(self):
        report = self.make_report()
        self.assertEqual(report.status, "done")
        self.assertEqual(report.records_in, 5)
        self.assertEqual(report.records_out, 4)
        self.assertEqual(len(report.rejected), 1)

    def test_failed_store_means_nothing_was_saved(self):
        report = self.make_report(store_status="failed")
        self.assertEqual(report.status, "failed")
        self.assertEqual(report.records_out, 0)

    def test_empty_report(self):
        report = PipelineReport("nothing")
        self.assertEqual(report.records_in, 0)
        self.assertEqual(report.records_out, 0)
        self.assertEqual(report.status, "done")

    def test_write_json(self):
        report = self.make_report()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "run.json")
            report.write_json(path)
            with open(path, encoding="utf-8") as handle:
                data = json.load(handle)
        self.assertEqual(data["records_out"], 4)
        self.assertEqual(data["rejected_count"], 1)
        self.assertEqual([stage["name"] for stage in data["stages"]], ["Acquire", "Validate", "Store"])


if __name__ == "__main__":
    unittest.main()
