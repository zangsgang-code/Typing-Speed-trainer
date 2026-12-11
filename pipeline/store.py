"""Stage 5, Store: save the processed passages as practice texts."""

import sqlite3

from .base import PipelineStage
from .errors import StoreError


class StoreStage(PipelineStage):
    name = "Store"

    def run(self, records, context):
        if context.dry_run:
            return list(records)
        if context.db is None:
            raise StoreError("No database connection was given to the Store stage.")
        try:
            context.db.executemany(
                "INSERT INTO texts (title, level, content, created_by, source, attribution, difficulty) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        passage.title,
                        passage.level,
                        passage.content,
                        context.triggered_by,
                        passage.source,
                        passage.attribution,
                        passage.difficulty,
                    )
                    for passage in records
                ],
            )
            context.db.commit()
        except sqlite3.Error as exc:
            context.db.rollback()
            raise StoreError(f"Saving the passages failed: {exc}") from exc
        return list(records)
