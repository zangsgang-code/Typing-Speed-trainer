"""Domain models shared by the pipeline, the services and the web app."""

from .passage import LEVELS, Passage
from .pipeline_report import PipelineReport, StageReport

__all__ = ["LEVELS", "Passage", "PipelineReport", "StageReport"]
