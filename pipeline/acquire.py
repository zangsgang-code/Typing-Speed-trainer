"""Stage 1, Acquire: read raw rows from a CSV file, JSON or the ZenQuotes API."""

from .base import PipelineStage
from .errors import AcquireError


class AcquireStage(PipelineStage):
    name = "Acquire"

    def __init__(self, source):
        super().__init__()
        self.source = source

    def run(self, records, context):
        rows = self.source.read()
        if not rows:
            raise AcquireError(f"{self.source.describe()} did not contain any passages.")
        return rows
