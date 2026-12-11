"""Stage 4, Process: score each passage's difficulty and decide its level."""

from .base import PipelineStage


class ProcessStage(PipelineStage):
    name = "Process"

    def run(self, records, context):
        processed = []
        for passage in records:
            passage.compute_difficulty()
            if not passage.level:
                passage.level = passage.suggested_level()
            processed.append(passage)
        return processed
