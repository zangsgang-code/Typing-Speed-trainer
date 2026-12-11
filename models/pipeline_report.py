"""Reports that describe what each pipeline stage did."""

import json
from dataclasses import asdict, dataclass, field


@dataclass
class StageReport:
    name: str
    status: str = "pending"
    records_in: int = 0
    records_out: int = 0
    rejected: list = field(default_factory=list)
    duration_ms: float = 0.0
    message: str = ""

    @property
    def rejected_count(self):
        return len(self.rejected)

    def to_dict(self):
        data = asdict(self)
        data["rejected_count"] = self.rejected_count
        return data


class PipelineReport:
    """Collects the stage reports of one pipeline run."""

    def __init__(self, source, dry_run=False):
        self.source = source
        self.dry_run = dry_run
        self.stages = []
        self.run_id = None
        self.started_at = None
        self.duration_ms = 0.0

    def add(self, stage_report):
        self.stages.append(stage_report)

    @property
    def status(self):
        if any(stage.status == "failed" for stage in self.stages):
            return "failed"
        return "done"

    @property
    def records_in(self):
        return self.stages[0].records_out if self.stages else 0

    @property
    def records_out(self):
        stored = [stage for stage in self.stages if stage.name == "Store" and stage.status == "done"]
        return stored[0].records_out if stored else 0

    @property
    def rejected(self):
        return [row for stage in self.stages for row in stage.rejected]

    def to_dict(self):
        return {
            "run_id": self.run_id,
            "source": self.source,
            "dry_run": self.dry_run,
            "status": self.status,
            "started_at": self.started_at,
            "duration_ms": round(self.duration_ms, 1),
            "records_in": self.records_in,
            "records_out": self.records_out,
            "rejected_count": len(self.rejected),
            "stages": [stage.to_dict() for stage in self.stages],
        }

    def write_json(self, path):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.to_dict(), handle, indent=2)
