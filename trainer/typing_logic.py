from collections import Counter
from dataclasses import dataclass, field

CHARS_PER_WORD = 5
KEY_NAMES = {" ": "Space", "\n": "Enter", "\t": "Tab"}


@dataclass
class TypingResult:
    typed_chars: int
    correct_chars: int
    error_count: int
    elapsed_seconds: float
    wpm: float
    raw_wpm: float
    accuracy: float
    char_errors: Counter = field(default_factory=Counter)

    def top_errors(self, limit=5):
        return [
            (expected, typed, count)
            for (expected, typed), count in self.char_errors.most_common(limit)
        ]


def collapse_whitespace(text):
    return " ".join(text.split())


def normalize_typed(text):
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def key_name(character):
    if character is None or character == "":
        return "nothing"
    return KEY_NAMES.get(character, character)


def words_per_minute(characters, seconds):
    if seconds <= 0:
        return 0.0
    return round((characters / CHARS_PER_WORD) / (seconds / 60), 1)


def accuracy_percent(correct, typed):
    if typed <= 0:
        return 0.0
    return round(correct / typed * 100, 1)


def compare_texts(target, typed):
    errors = Counter()
    correct = 0
    for expected, actual in zip(target, typed):
        if expected == actual:
            correct += 1
        else:
            errors[(expected, actual)] += 1
    return correct, errors


def evaluate(target, typed, elapsed_seconds):
    typed = normalize_typed(typed)[: len(target)]
    correct, errors = compare_texts(target, typed)
    typed_count = len(typed)
    return TypingResult(
        typed_chars=typed_count,
        correct_chars=correct,
        error_count=typed_count - correct,
        elapsed_seconds=round(elapsed_seconds, 2),
        wpm=words_per_minute(correct, elapsed_seconds),
        raw_wpm=words_per_minute(typed_count, elapsed_seconds),
        accuracy=accuracy_percent(correct, typed_count),
        char_errors=errors,
    )


def build_diff(target, typed, tail=60):
    typed = normalize_typed(typed)[: len(target)]
    cells = []
    for index, expected in enumerate(target[: len(typed) + tail]):
        if index < len(typed):
            actual = typed[index]
            status = "correct" if actual == expected else "wrong"
        else:
            actual, status = "", "pending"
        cells.append({"expected": expected, "typed": actual, "status": status})
    return cells


def speed_verdict(wpm, accuracy):
    if accuracy < 85:
        return "Slow down a little. Accuracy first, then the speed will follow."
    if wpm < 25:
        return "A steady start. Keep your eyes on the screen and build rhythm."
    if wpm < 40:
        return "Solid pace. Regular practice will push you past 40 WPM."
    if wpm < 60:
        return "Above average speed with good control. Nicely done."
    return "Excellent! That is a professional-level typing speed."
