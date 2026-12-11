"""The Passage class: one practice text moving through the processing pipeline."""

import string

LEVELS = ("beginner", "intermediate", "advanced")

# Difficulty score thresholds (0-100 scale) used to suggest a level.
BEGINNER_MAX_SCORE = 31.0
INTERMEDIATE_MAX_SCORE = 45.0


class Passage:
    """A practice passage with its text statistics.

    Public attributes (title, level, source, attribution) may be changed by the
    pipeline stages. The text itself is kept in a private attribute and can only
    be replaced through replace_content(), which checks the new value.
    """

    def __init__(self, title, content, level="", source="csv", attribution=None, row_number=None):
        if not isinstance(content, str):
            raise TypeError("Passage content must be a string.")
        self.title = title
        self.level = level
        self.source = source
        self.attribution = attribution
        self.row_number = row_number
        self.__content = content
        self._difficulty = None

    @property
    def content(self):
        return self.__content

    @property
    def difficulty(self):
        return self._difficulty

    def replace_content(self, new_content):
        if not isinstance(new_content, str) or not new_content.strip():
            raise ValueError("A passage needs some text.")
        self.__content = new_content

    def words(self):
        return self.__content.split()

    def word_count(self):
        return len(self.words())

    def average_word_length(self):
        words = self.words()
        if not words:
            return 0.0
        letters = sum(len(word.strip(string.punctuation)) for word in words)
        return letters / len(words)

    def symbol_ratio(self):
        text = self.__content
        if not text:
            return 0.0
        symbols = sum(1 for char in text if char in string.punctuation or char.isdigit())
        return symbols / len(text)

    def capital_ratio(self):
        letters = [char for char in self.__content if char.isalpha()]
        if not letters:
            return 0.0
        return sum(1 for char in letters if char.isupper()) / len(letters)

    def compute_difficulty(self):
        """Score from 0 (easiest) to 100 (hardest).

        Longer words, more digits and punctuation, more capital letters and a
        longer passage all make typing harder. The square root (** 0.5) keeps
        very long passages from dominating the score.
        """
        score = (
            (self.average_word_length() - 3) * 9
            + self.symbol_ratio() * 180
            + self.capital_ratio() * 40
            + self.word_count() ** 0.5 * 2.5
        )
        self._difficulty = round(max(0.0, min(100.0, score)), 1)
        return self._difficulty

    def suggested_level(self):
        score = self._difficulty if self._difficulty is not None else self.compute_difficulty()
        if score <= BEGINNER_MAX_SCORE:
            return "beginner"
        elif score <= INTERMEDIATE_MAX_SCORE:
            return "intermediate"
        else:
            return "advanced"

    def fingerprint(self):
        """Lower-case words without punctuation, used to spot exact duplicates."""
        cleaned = (word.strip(string.punctuation).lower() for word in self.words())
        return " ".join(word for word in cleaned if word)

    def word_tuple(self):
        return tuple(self.fingerprint().split())

    def to_record(self):
        return {
            "title": self.title,
            "level": self.level,
            "content": self.__content,
            "source": self.source,
            "attribution": self.attribution,
            "difficulty": self._difficulty,
        }

    def __repr__(self):
        return f"Passage(title={self.title!r}, level={self.level!r}, words={self.word_count()})"
