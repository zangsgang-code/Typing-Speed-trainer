import pytest

from trainer.typing_logic import (
    accuracy_percent,
    build_diff,
    collapse_whitespace,
    compare_texts,
    evaluate,
    key_name,
    speed_verdict,
    words_per_minute,
)


def test_words_per_minute_uses_five_characters_per_word():
    assert words_per_minute(250, 60) == 50.0


def test_words_per_minute_handles_zero_time():
    assert words_per_minute(100, 0) == 0.0


def test_accuracy_percent():
    assert accuracy_percent(45, 50) == 90.0
    assert accuracy_percent(0, 0) == 0.0


def test_compare_texts_counts_errors_by_character():
    correct, errors = compare_texts("hello world", "hellp wprld")
    assert correct == 9
    assert errors[("o", "p")] == 2


def test_evaluate_reports_speed_accuracy_and_errors():
    result = evaluate("aaaaaaaaaa", "aaaaabaaaa", 12)
    assert result.typed_chars == 10
    assert result.correct_chars == 9
    assert result.error_count == 1
    assert result.accuracy == 90.0
    assert result.wpm == 9.0
    assert result.raw_wpm == 10.0
    assert result.top_errors() == [("a", "b", 1)]


def test_evaluate_partial_text_counts_only_what_was_typed():
    result = evaluate("the quick brown fox", "the quick", 6)
    assert result.typed_chars == 9
    assert result.correct_chars == 9
    assert result.accuracy == 100.0
    assert result.wpm == 18.0


def test_evaluate_ignores_characters_beyond_the_target():
    result = evaluate("abc", "abcdef", 6)
    assert result.typed_chars == 3
    assert result.accuracy == 100.0


def test_newlines_in_typed_text_count_as_spaces():
    result = evaluate("a b", "a\nb", 3)
    assert result.correct_chars == 3


def test_collapse_whitespace():
    assert collapse_whitespace("  one\n two   three ") == "one two three"


@pytest.mark.parametrize(
    "character, expected",
    [(" ", "Space"), ("\n", "Enter"), ("\t", "Tab"), ("a", "a"), ("", "nothing")],
)
def test_key_name(character, expected):
    assert key_name(character) == expected


def test_build_diff_marks_each_character():
    cells = build_diff("cat", "cot", tail=0)
    assert [cell["status"] for cell in cells] == ["correct", "wrong", "correct"]
    assert cells[1]["typed"] == "o"


def test_build_diff_includes_pending_tail():
    cells = build_diff("catalog", "ca", tail=2)
    assert [cell["status"] for cell in cells] == ["correct", "correct", "pending", "pending"]


def test_speed_verdict_prioritises_accuracy():
    assert "Accuracy first" in speed_verdict(90, 70)
    assert "Excellent" in speed_verdict(75, 98)
