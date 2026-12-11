"""The PipelineStage base class. Every stage subclass overrides run()."""

import time

from models import StageReport


class PipelineContext:
    """Shared information the stages need: the database and the passages we already have."""

    def __init__(self, db=None, triggered_by=None, existing=None, dry_run=False):
        self.db = db
        self.triggered_by = triggered_by
        self.existing = existing or []
        self.dry_run = dry_run


class PipelineStage:
    """One step of the pipeline.

    Subclasses override run(records, context) and call reject() for bad rows.
    execute() wraps run() with timing and counting, so every stage reports the
    same numbers in the same way.
    """

    name = "Stage"

    def __init__(self):
        self._rejected = []

    def run(self, records, context):
        raise NotImplementedError("Each stage must implement run().")

    def reject(self, row_number, title, reason):
        self._rejected.append({"stage": self.name, "row": row_number, "title": title or "", "reason": reason})

    def execute(self, records, context):
        self._rejected = []
        report = StageReport(name=self.name, records_in=len(records) if records is not None else 0)
        started = time.perf_counter()
        try:
            output = self.run(records, context)
        except Exception:
            report.status = "failed"
            report.rejected = list(self._rejected)
            raise
        finally:
            report.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        report.status = "done"
        report.records_out = len(output)
        report.rejected = list(self._rejected)
        return output, report
