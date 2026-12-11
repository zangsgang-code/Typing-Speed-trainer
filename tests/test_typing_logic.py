import unittest
from trainer.typing_logic import (
    accuracy_percent,
    build_diff,
    collapse_whitespace,
    compare_texts,
    evaluate,
    format_duration,
    key_name,
    speed_verdict,
    words_per_minute,
)


class TypingLogicTests(unittest.TestCase):

    def test_words_per_minute_uses_five_characters_per_word(self):
        self.assertEqual(words_per_minute(250, 60), 50.0)

    def test_words_per_minute_handles_zero_time(self):
        self.assertEqual(words_per_minute(100, 0), 0.0)

    def test_accuracy_percent(self):
        self.assertEqual(accuracy_percent(45, 50), 90.0)
        self.assertEqual(accuracy_percent(0, 0), 0.0)

    def test_compare_texts_counts_errors_by_character(self):
        correct, errors = compare_texts("hello world", "hellp wprld")
        self.assertEqual(correct, 9)
        self.assertEqual(errors["o", "p"], 2)

    def test_evaluate_reports_speed_accuracy_and_errors(self):
        result = evaluate("aaaaaaaaaa", "aaaaabaaaa", 12)
        self.assertEqual(result.typed_chars, 10)
        self.assertEqual(result.correct_chars, 9)
        self.assertEqual(result.error_count, 1)
        self.assertEqual(result.accuracy, 90.0)
        self.assertEqual(result.wpm, 9.0)
        self.assertEqual(result.raw_wpm, 10.0)
        self.assertEqual(result.top_errors(), [("a", "b", 1)])

    def test_evaluate_partial_text_counts_only_what_was_typed(self):
        result = evaluate("the quick brown fox", "the quick", 6)
        self.assertEqual(result.typed_chars, 9)
        self.assertEqual(result.correct_chars, 9)
        self.assertEqual(result.accuracy, 100.0)
        self.assertEqual(result.wpm, 18.0)

    def test_evaluate_ignores_characters_beyond_the_target(self):
        result = evaluate("abc", "abcdef", 6)
        self.assertEqual(result.typed_chars, 3)
        self.assertEqual(result.accuracy, 100.0)

    def test_newlines_in_typed_text_count_as_spaces(self):
        result = evaluate("a b", "a\nb", 3)
        self.assertEqual(result.correct_chars, 3)

    def test_collapse_whitespace(self):
        self.assertEqual(collapse_whitespace("  one\n two   three "), "one two three")

    def test_key_name(self):
        for character, expected in [
            (" ", "Space"),
            ("\n", "Enter"),
            ("\t", "Tab"),
            ("a", "a"),
            ("", "nothing"),
        ]:
            with self.subTest(character=character, expected=expected):
                self.assertEqual(key_name(character), expected)

    def test_build_diff_marks_each_character(self):
        cells = build_diff("cat", "cot", tail=0)
        self.assertEqual([cell["status"] for cell in cells], ["correct", "wrong", "correct"])
        self.assertEqual(cells[1]["typed"], "o")

    def test_build_diff_includes_pending_tail(self):
        cells = build_diff("catalog", "ca", tail=2)
        self.assertEqual(
            [cell["status"] for cell in cells], ["correct", "correct", "pending", "pending"]
        )

    def test_speed_verdict_prioritises_accuracy(self):
        self.assertIn("Accuracy first", speed_verdict(90, 70))
        self.assertIn("Excellent", speed_verdict(75, 98))

    def test_format_duration_uses_floor_division_and_modulo(self):
        cases = [(0, "0:00"), (9.4, "0:09"), (59.5, "1:00"), (60, "1:00"), (75.4, "1:15"), (3600, "60:00")]
        for seconds, expected in cases:
            with self.subTest(seconds=seconds):
                self.assertEqual(format_duration(seconds), expected)


if __name__ == "__main__":
    unittest.main()
