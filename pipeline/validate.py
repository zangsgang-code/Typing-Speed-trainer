"""Stage 2, Validate: check every raw row against a list of rules.

Each rule is its own class with a check() method (polymorphism). A rule raises
ValidationError, and the stage rejects that row with the rule's reason.
"""

from models import LEVELS, Passage

from .base import PipelineStage
from .errors import ValidationError

FIXABLE_CHARACTERS = {
    "‘": "'",
    "’": "'",
    "“": '"',
    "”": '"',
    "–": "-",
    "—": "-",
    "…": "...",
    " ": " ",
    "\t": " ",
    "\n": " ",
    "\r": " ",
}


class Rule:
    """Base class for one validation rule."""

    field = "row"

    def check(self, row):
        raise NotImplementedError

    def fail(self, reason, row):
        raise ValidationError(self.field, reason, row.get("row"))


class RequiredFieldsRule(Rule):
    field = "title/content"

    def check(self, row):
        for name in ("title", "content"):
            value = row.get(name)
            if not isinstance(value, str):
                self.fail(f"{name} must be text", row)
            if not value.strip():
                self.fail(f"{name} is missing", row)


class LengthRule(Rule):
    def __init__(self, field, minimum, maximum):
        self.field = field
        self.minimum = minimum
        self.maximum = maximum

    def check(self, row):
        length = len(" ".join(str(row.get(self.field, "")).split()))
        if length < self.minimum:
            self.fail(f"must be at least {self.minimum} characters (has {length})", row)
        if length > self.maximum:
            self.fail(f"must be at most {self.maximum} characters (has {length})", row)


class LevelRule(Rule):
    field = "level"

    def check(self, row):
        level = str(row.get("level") or "").strip().lower()
        if level and level not in LEVELS:
            self.fail(f'"{level}" is not a level; use beginner, intermediate, advanced or leave it blank', row)


class TypeableCharactersRule(Rule):
    """Students type on a standard keyboard, so only plain ASCII (or characters
    the Clean stage can convert, like curly quotes) is allowed."""

    field = "content"

    def check(self, row):
        for char in str(row.get("content", "")):
            if char in FIXABLE_CHARACTERS:
                continue
            if not (32 <= ord(char) <= 126):
                self.fail(f'contains "{char}", which cannot be typed on a standard keyboard', row)


DEFAULT_RULES = (
    RequiredFieldsRule(),
    LengthRule("title", 3, 80),
    LengthRule("content", 40, 700),
    LevelRule(),
    TypeableCharactersRule(),
)


class ValidateStage(PipelineStage):
    name = "Validate"

    def __init__(self, rules=DEFAULT_RULES):
        super().__init__()
        self.rules = tuple(rules)

    def run(self, records, context):
        if not isinstance(records, list):
            raise TypeError("ValidateStage expects a list of rows.")
        passages = []
        for row in records:
            try:
                for rule in self.rules:
                    rule.check(row)
            except ValidationError as error:
                self.reject(row.get("row"), str(row.get("title") or ""), f"{error.field}: {error.reason}")
                continue
            else:
                passages.append(
                    Passage(
                        title=row["title"],
                        content=row["content"],
                        level=str(row.get("level") or "").strip().lower(),
                        source=row.get("source", "csv"),
                        attribution=row.get("attribution"),
                        row_number=row.get("row"),
                    )
                )
        return passages
