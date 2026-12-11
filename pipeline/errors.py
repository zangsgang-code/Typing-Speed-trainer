"""Custom exceptions raised by the pipeline stages."""


class PipelineError(Exception):
    """Base class for every pipeline problem."""


class AcquireError(PipelineError):
    """The input could not be read (missing file, wrong columns, API down)."""


class ValidationError(PipelineError):
    """One row breaks a rule. The row is rejected with this reason."""

    def __init__(self, field, reason, row_number=None):
        self.field = field
        self.reason = reason
        self.row_number = row_number
        super().__init__(f"{field}: {reason}")


class DuplicatePassageError(PipelineError):
    """The passage is the same as, or nearly the same as, one we already have."""

    def __init__(self, title, match_title, similarity):
        self.title = title
        self.match_title = match_title
        self.similarity = similarity
        if similarity >= 1:
            message = f'Duplicate of "{match_title}"'
        else:
            message = f'Nearly the same as "{match_title}" ({similarity:.0%} similar)'
        super().__init__(message)


class StoreError(PipelineError):
    """The cleaned passages could not be saved to the database."""
