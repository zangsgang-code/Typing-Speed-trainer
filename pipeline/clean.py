"""Stage 3, Clean: fix formats and remove duplicates.

Exact duplicates are found with a set of fingerprints. Near duplicates (the same
passage with a few words changed) are found with a word-level edit distance,
which is computed recursively.
"""

from functools import lru_cache

from .base import PipelineStage
from .errors import DuplicatePassageError
from .validate import FIXABLE_CHARACTERS

NEAR_DUPLICATE_SIMILARITY = 0.85


def normalize_text(text):
    for bad, good in FIXABLE_CHARACTERS.items():
        text = text.replace(bad, good)
    return " ".join(text.split())


def normalize_title(title):
    title = " ".join(str(title).split())
    return title[:1].upper() + title[1:]


def word_edit_distance(first, second):
    """Fewest word insertions, deletions or replacements that turn one word list into the other.

    Recursion fits this problem: the distance of two lists is built from the
    distances of shorter lists. The base case is reached when one list is empty,
    and lru_cache stops the same sub-problem from being solved twice.
    """
    first, second = tuple(first), tuple(second)

    @lru_cache(maxsize=None)
    def distance(i, j):
        if i == len(first):
            return len(second) - j
        if j == len(second):
            return len(first) - i
        if first[i] == second[j]:
            return distance(i + 1, j + 1)
        return 1 + min(distance(i + 1, j), distance(i, j + 1), distance(i + 1, j + 1))

    return distance(0, 0)


def similarity(first, second):
    longest = max(len(first), len(second))
    if longest == 0:
        return 1.0
    return 1 - word_edit_distance(first, second) / longest


class CleanStage(PipelineStage):
    name = "Clean"

    def __init__(self, threshold=NEAR_DUPLICATE_SIMILARITY):
        super().__init__()
        self.threshold = threshold

    def _find_duplicate(self, passage, known, seen_fingerprints):
        fingerprint = passage.fingerprint()
        if fingerprint in seen_fingerprints:
            match = next(title for title, words in known if " ".join(words) == fingerprint)
            raise DuplicatePassageError(passage.title, match, 1.0)
        words = passage.word_tuple()
        for title, other in known:
            if not other or abs(len(other) - len(words)) > max(len(words), len(other)) * (1 - self.threshold):
                continue
            score = similarity(words, other)
            if score >= self.threshold:
                raise DuplicatePassageError(passage.title, title, score)

    def run(self, records, context):
        known = [(title, tuple(words)) for title, words in context.existing]
        seen_fingerprints = {" ".join(words) for _, words in known}
        cleaned = []
        for passage in records:
            passage.title = normalize_title(passage.title)
            passage.replace_content(normalize_text(passage.content))
            passage.level = passage.level.strip().lower()
            try:
                self._find_duplicate(passage, known, seen_fingerprints)
            except DuplicatePassageError as error:
                self.reject(passage.row_number, passage.title, str(error))
                continue
            seen_fingerprints.add(passage.fingerprint())
            known.append((passage.title, passage.word_tuple()))
            cleaned.append(passage)
        return cleaned
