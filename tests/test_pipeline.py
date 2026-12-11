"""Unit tests for every pipeline stage: a positive, a negative and a boundary case each."""

import csv
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from models import Passage, StageReport
from pipeline import run as pipeline_run
from pipeline.acquire import AcquireStage
from pipeline.base import PipelineContext, PipelineStage
from pipeline.clean import CleanStage, normalize_text, normalize_title, similarity, word_edit_distance
from pipeline.errors import AcquireError, DuplicatePassageError, PipelineError, StoreError, ValidationError
from pipeline.process import ProcessStage
from pipeline.sources import CsvSource, JsonSource, PassageSource, ZenQuotesSource
from pipeline.store import StoreStage
from pipeline.validate import (
    DEFAULT_RULES,
    LengthRule,
    LevelRule,
    RequiredFieldsRule,
    Rule,
    TypeableCharactersRule,
    ValidateStage,
)
from services.errors import ServiceUnavailableError
from tests.base import AppTestCase
from trainer.db import get_db

GOOD_CONTENT = "The quick brown fox jumps over the lazy dog near the quiet river bank."


def row(**overrides):
    data = {"row": 2, "title": "Fox Drill", "level": "beginner", "content": GOOD_CONTENT, "source": "csv"}
    data.update(overrides)
    return data


def passage(title="Fox Drill", content=GOOD_CONTENT, level="beginner", row_number=2):
    return Passage(title, content, level=level, row_number=row_number)


class ListSource(PassageSource):
    """A source for tests: returns the rows it was given."""

    label = "test rows"

    def __init__(self, rows):
        self.rows = rows

    def read(self):
        return list(self.rows)


class AcquireStageTests(unittest.TestCase):
    def test_reads_rows_from_csv_text(self):
        text = "title,level,content\nFox Drill,beginner,%s\n" % GOOD_CONTENT
        rows, report = AcquireStage(CsvSource(text=text)).execute(None, PipelineContext())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["row"], 2)
        self.assertEqual(rows[0]["title"], "Fox Drill")
        self.assertEqual(report.status, "done")
        self.assertEqual(report.records_out, 1)

    def test_missing_column_raises_acquire_error(self):
        with self.assertRaises(AcquireError) as caught:
            AcquireStage(CsvSource(text="title,content\nA,B\n")).execute(None, PipelineContext())
        self.assertIn("level", str(caught.exception))

    def test_header_only_file_is_empty(self):
        with self.assertRaisesRegex(AcquireError, "did not contain any passages"):
            AcquireStage(CsvSource(text="title,level,content\n")).execute(None, PipelineContext())

    def test_missing_file_raises_acquire_error(self):
        with self.assertRaisesRegex(AcquireError, "Could not open"):
            CsvSource(path="/no/such/file.csv").read()

    def test_json_source_reads_a_list(self):
        rows = JsonSource(rows=[{"title": "A title", "content": GOOD_CONTENT}, "not a dict"]).read()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["source"], "json")
        self.assertEqual(rows[1]["title"], "")

    def test_json_source_rejects_bad_json_and_non_lists(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            handle.write("{not json")
        self.addCleanup(os.remove, handle.name)
        with self.assertRaisesRegex(AcquireError, "not valid JSON"):
            JsonSource(path=handle.name).read()
        with self.assertRaisesRegex(AcquireError, "must be a list"):
            JsonSource(rows={"title": "x"}).read()

    def test_sources_need_input(self):
        with self.assertRaises(ValueError):
            CsvSource()
        with self.assertRaises(ValueError):
            JsonSource()

    def test_zenquotes_source_turns_quotes_into_rows(self):
        service = mock.Mock()
        service.fetch_quotes.return_value = [{"text": "Keep going.", "author": "Ada"}]
        rows = ZenQuotesSource(service, limit=3).read()
        service.fetch_quotes.assert_called_once_with(3)
        self.assertEqual(rows[0]["title"], "Quote by Ada")
        self.assertEqual(rows[0]["source"], "zenquotes")
        self.assertEqual(rows[0]["attribution"], "Ada")

    def test_zenquotes_failure_becomes_acquire_error(self):
        service = mock.Mock()
        service.fetch_quotes.side_effect = ServiceUnavailableError("The quotes service is busy.")
        with self.assertRaisesRegex(AcquireError, "busy"):
            ZenQuotesSource(service).read()

    def test_base_source_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            PassageSource().read()
        self.assertEqual(PassageSource().describe(), "source")

    def test_sources_describe_themselves(self):
        self.assertEqual(CsvSource(text="x", name="mine.csv").describe(), "CSV: mine.csv")
        self.assertEqual(JsonSource(rows=[]).describe(), "JSON: request body")
        self.assertEqual(ZenQuotesSource(mock.Mock()).describe(), "ZenQuotes API")


class ValidateStageTests(unittest.TestCase):
    def run_stage(self, rows):
        stage = ValidateStage()
        return stage.execute(rows, PipelineContext())

    def test_good_row_becomes_a_passage(self):
        passages, report = self.run_stage([row(level=" Beginner ")])
        self.assertIsInstance(passages[0], Passage)
        self.assertEqual(passages[0].level, "beginner")
        self.assertEqual(report.rejected_count, 0)

    def test_bad_rows_are_rejected_with_reasons(self):
        rows = [
            row(row=2, title=""),
            row(row=3, content="Too short."),
            row(row=4, level="expert"),
            row(row=5, content=GOOD_CONTENT + " \U0001f600"),
            row(row=6, title=None),
        ]
        passages, report = self.run_stage(rows)
        self.assertEqual(passages, [])
        reasons = [item["reason"] for item in report.rejected]
        self.assertIn("title is missing", reasons[0])
        self.assertIn("at least 40 characters", reasons[1])
        self.assertIn('"expert" is not a level', reasons[2])
        self.assertIn("cannot be typed", reasons[3])
        self.assertIn("must be text", reasons[4])
        self.assertEqual([item["row"] for item in report.rejected], [2, 3, 4, 5, 6])

    def test_length_limits_are_inclusive(self):
        rule = LengthRule("content", 40, 700)
        rule.check(row(content="a" * 40))
        rule.check(row(content="a" * 700))
        with self.assertRaises(ValidationError):
            rule.check(row(content="a" * 39))
        with self.assertRaises(ValidationError):
            rule.check(row(content="a" * 701))

    def test_blank_level_is_allowed(self):
        passages, _ = self.run_stage([row(level="")])
        self.assertEqual(passages[0].level, "")

    def test_curly_quotes_are_allowed_because_clean_fixes_them(self):
        passages, _ = self.run_stage([row(content="“Quoted” " + GOOD_CONTENT)])
        self.assertEqual(len(passages), 1)

    def test_empty_list_gives_empty_output(self):
        passages, report = self.run_stage([])
        self.assertEqual(passages, [])
        self.assertEqual(report.records_in, 0)

    def test_stage_needs_a_list(self):
        with self.assertRaises(TypeError):
            ValidateStage().run(None, PipelineContext())

    def test_validation_error_keeps_its_details(self):
        with self.assertRaises(ValidationError) as caught:
            LevelRule().check(row(level="pro", row=9))
        self.assertEqual(caught.exception.field, "level")
        self.assertEqual(caught.exception.row_number, 9)
        self.assertIsInstance(caught.exception, PipelineError)

    def test_rules_share_one_interface(self):
        self.assertEqual(len(DEFAULT_RULES), 5)
        for rule in DEFAULT_RULES:
            with self.subTest(rule=type(rule).__name__):
                self.assertIsInstance(rule, Rule)
                self.assertIsNot(type(rule).check, Rule.check)
                self.assertIsNone(rule.check(row()))
        with self.assertRaises(NotImplementedError):
            Rule().check(row())

    def test_custom_rule_list(self):
        stage = ValidateStage(rules=[RequiredFieldsRule(), TypeableCharactersRule()])
        passages, _ = stage.execute([row(content="short but fine")], PipelineContext())
        self.assertEqual(len(passages), 1)


class CleanStageTests(unittest.TestCase):
    def run_stage(self, passages, existing=None):
        return CleanStage().execute(passages, PipelineContext(existing=existing))

    def test_text_and_title_are_tidied(self):
        item = passage(title="  fox   drill ", content="“Hello”   world—it’s  " + GOOD_CONTENT)
        cleaned, report = self.run_stage([item])
        self.assertEqual(cleaned[0].title, "Fox drill")
        self.assertTrue(cleaned[0].content.startswith('"Hello" world-it\'s The'))
        self.assertNotIn("  ", cleaned[0].content)
        self.assertEqual(report.records_out, 1)

    def test_exact_duplicate_in_the_same_batch_is_rejected(self):
        cleaned, report = self.run_stage([passage(row_number=2), passage(title="Copy", row_number=3)])
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(report.rejected[0]["row"], 3)
        self.assertIn('Duplicate of "Fox Drill"', report.rejected[0]["reason"])

    def test_near_duplicate_of_an_existing_text_is_rejected(self):
        existing = [("Original", passage().word_tuple())]
        changed = GOOD_CONTENT.replace("quiet", "calm")
        cleaned, report = self.run_stage([passage(title="Changed", content=changed)], existing)
        self.assertEqual(cleaned, [])
        self.assertIn("Nearly the same", report.rejected[0]["reason"])

    def test_threshold_boundary(self):
        words = tuple("one two three four five six seven eight nine ten".split())
        nine_same = words[:9] + ("eleven",)
        eight_same = words[:8] + ("eleven", "twelve")
        self.assertAlmostEqual(similarity(words, nine_same), 0.9)
        self.assertAlmostEqual(similarity(words, eight_same), 0.8)
        stage = CleanStage(threshold=0.85)
        existing = [("Numbers", words)]
        kept, _ = stage.execute([Passage("A", " ".join(eight_same))], PipelineContext(existing=existing))
        self.assertEqual(len(kept), 1)
        dropped, _ = CleanStage(0.85).execute([Passage("B", " ".join(nine_same))], PipelineContext(existing=existing))
        self.assertEqual(dropped, [])

    def test_different_text_is_kept(self):
        existing = [("Other", ("completely", "different", "words"))]
        cleaned, _ = self.run_stage([passage()], existing)
        self.assertEqual(len(cleaned), 1)

    def test_recursive_edit_distance(self):
        self.assertEqual(word_edit_distance([], []), 0)
        self.assertEqual(word_edit_distance(["a"], []), 1)
        self.assertEqual(word_edit_distance([], ["a", "b"]), 2)
        self.assertEqual(word_edit_distance(["a", "b", "c"], ["a", "x", "c"]), 1)
        self.assertEqual(word_edit_distance(["a", "b"], ["b", "a"]), 2)
        self.assertEqual(similarity((), ()), 1.0)

    def test_edit_distance_handles_long_passages(self):
        long_words = ["word%d" % number for number in range(120)]
        self.assertEqual(word_edit_distance(long_words, long_words[1:]), 1)

    def test_duplicate_error_message(self):
        with self.assertRaises(DuplicatePassageError) as caught:
            raise DuplicatePassageError("New", "Old", 0.9)
        self.assertIn("90% similar", str(caught.exception))
        self.assertEqual(caught.exception.match_title, "Old")

    def test_helpers(self):
        self.assertEqual(normalize_text("a…  b c"), "a... b c")
        self.assertEqual(normalize_title("hello"), "Hello")
        self.assertEqual(normalize_title(""), "")


class ProcessStageTests(unittest.TestCase):
    def test_blank_level_is_filled_from_difficulty(self):
        item = passage(level="")
        processed, report = ProcessStage().execute([item], PipelineContext())
        self.assertIsNotNone(processed[0].difficulty)
        self.assertEqual(processed[0].level, processed[0].suggested_level())
        self.assertEqual(report.records_out, 1)

    def test_given_level_is_kept(self):
        item = passage(level="advanced")
        processed, _ = ProcessStage().execute([item], PipelineContext())
        self.assertEqual(processed[0].level, "advanced")

    def test_difficulty_is_clamped_between_0_and_100(self):
        easy = Passage("Easy", "a a a a")
        hard = Passage("Hard", "#$%^&*()!@ " * 60)
        ProcessStage().execute([easy, hard], PipelineContext())
        self.assertEqual(easy.difficulty, 0.0)
        self.assertEqual(hard.difficulty, 100.0)

    def test_empty_input(self):
        processed, report = ProcessStage().execute([], PipelineContext())
        self.assertEqual(processed, [])
        self.assertEqual(report.status, "done")


class StoreStageTests(AppTestCase):
    seed = False

    def test_passages_are_saved(self):
        item = passage(title="Saved Drill")
        item.compute_difficulty()
        with self.app.app_context():
            db = get_db()
            stored, report = StoreStage().execute([item], PipelineContext(db=db))
        self.assertEqual(report.records_out, 1)
        saved = self.query("SELECT * FROM texts WHERE title = 'Saved Drill'")[0]
        self.assertEqual(saved["source"], "csv")
        self.assertEqual(saved["difficulty"], item.difficulty)

    def test_dry_run_saves_nothing(self):
        before = self.query("SELECT COUNT(*) AS n FROM texts")[0]["n"]
        stored, _ = StoreStage().execute([passage()], PipelineContext(dry_run=True))
        self.assertEqual(len(stored), 1)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM texts")[0]["n"], before)

    def test_missing_database_raises_store_error(self):
        with self.assertRaisesRegex(StoreError, "No database"):
            StoreStage().execute([passage()], PipelineContext(db=None))

    def test_database_error_becomes_store_error(self):
        db = sqlite3.connect(":memory:")
        with self.assertRaisesRegex(StoreError, "Saving the passages failed"):
            StoreStage().execute([passage()], PipelineContext(db=db))
        db.close()

    def test_empty_batch_is_fine(self):
        with self.app.app_context():
            stored, report = StoreStage().execute([], PipelineContext(db=get_db()))
        self.assertEqual(stored, [])
        self.assertEqual(report.status, "done")


class StageBaseClassTests(unittest.TestCase):
    def test_run_must_be_overridden(self):
        with self.assertRaises(NotImplementedError):
            PipelineStage().run([], PipelineContext())

    def test_every_stage_overrides_run_and_inherits_execute(self):
        stages = pipeline_run.build_stages(ListSource([]))
        self.assertEqual([stage.name for stage in stages], list(pipeline_run.STAGE_NAMES))
        for stage in stages:
            with self.subTest(stage=stage.name):
                self.assertIsInstance(stage, PipelineStage)
                self.assertIsNot(type(stage).run, PipelineStage.run)
                self.assertIs(type(stage).execute, PipelineStage.execute)

    def test_failed_stage_reports_failure_and_reraises(self):
        class Broken(PipelineStage):
            name = "Broken"

            def run(self, records, context):
                self.reject(1, "x", "bad")
                raise StoreError("boom")

        with self.assertRaises(StoreError):
            Broken().execute([1, 2], PipelineContext())

    def test_pipeline_error_is_the_base_of_every_pipeline_exception(self):
        for exception in (AcquireError("x"), ValidationError("f", "r"), DuplicatePassageError("a", "b", 1), StoreError("x")):
            with self.subTest(exception=type(exception).__name__):
                with self.assertRaises(PipelineError):
                    raise exception


class RunPipelineTests(AppTestCase):
    seed = False

    def run_rows(self, rows, dry_run=False):
        with self.app.app_context():
            return pipeline_run.run_pipeline(
                ListSource(rows), get_db(), dry_run=dry_run, output_dir=str(self.output_dir)
            )

    def test_sample_csv_runs_end_to_end(self):
        with self.app.app_context():
            report = pipeline_run.run_pipeline(
                CsvSource(pipeline_run.SAMPLE_CSV), get_db(), output_dir=str(self.output_dir)
            )
        self.assertEqual(report.status, "done")
        self.assertEqual(report.records_in, 28)
        self.assertEqual(report.records_out, 22)
        self.assertEqual(len(report.rejected), 6)
        stages = self.query("SELECT * FROM pipeline_stages WHERE run_id = ? ORDER BY position", (report.run_id,))
        self.assertEqual([stage["name"] for stage in stages], list(pipeline_run.STAGE_NAMES))
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM pipeline_rejects")[0]["n"], 6)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM texts WHERE source = 'csv'")[0]["n"], 22)

    def test_second_run_rejects_everything_as_duplicates(self):
        rows = [row(row=2), row(row=3, title="Second", content=GOOD_CONTENT.replace("fox", "cat").replace("dog", "cow").replace("river", "creek").replace("bank", "path"))]
        first = self.run_rows(rows)
        second = self.run_rows(rows)
        self.assertEqual(first.records_out, 2)
        self.assertEqual(second.records_out, 0)
        self.assertEqual(len(second.rejected), 2)

    def test_failure_skips_the_remaining_stages(self):
        report = self.run_rows([])
        self.assertEqual(report.status, "failed")
        self.assertEqual([stage.status for stage in report.stages], ["failed"] + ["skipped"] * 4)
        self.assertEqual(report.records_out, 0)
        saved = self.query("SELECT status FROM pipeline_runs WHERE id = ?", (report.run_id,))[0]
        self.assertEqual(saved["status"], "failed")

    def test_dry_run_reports_but_does_not_save(self):
        before = self.query("SELECT COUNT(*) AS n FROM texts")[0]["n"]
        report = self.run_rows([row()], dry_run=True)
        self.assertEqual(report.records_out, 1)
        self.assertEqual(self.query("SELECT COUNT(*) AS n FROM texts")[0]["n"], before)
        self.assertIn("Dry run", pipeline_run.format_report(report))

    def test_output_files_are_written(self):
        self.run_rows([row(), row(row=3, title="")])
        with open(self.output_dir / "last_run.json", encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data["records_out"], 1)
        self.assertEqual(len(data["stages"]), 5)
        with open(self.output_dir / "rejects.csv", encoding="utf-8") as handle:
            rejects = list(csv.DictReader(handle))
        self.assertEqual(rejects[0]["row"], "3")
        log_text = (self.output_dir / "pipeline.log").read_text(encoding="utf-8")
        self.assertIn("stage=Validate status=done in=2 out=1 rejected=1", log_text)

    def test_make_source(self):
        self.assertIsInstance(pipeline_run.make_source("csv"), CsvSource)
        self.assertIsInstance(pipeline_run.make_source("json"), JsonSource)
        self.assertIsInstance(pipeline_run.make_source("quotes", quotes_service=mock.Mock()), ZenQuotesSource)
        with self.assertRaises(ValueError):
            pipeline_run.make_source("xml")

    def test_command_line_dry_run(self):
        output = io.StringIO()
        with mock.patch("trainer.create_app", return_value=self.app), redirect_stdout(output):
            code = pipeline_run.main(["--dry-run"])
        self.assertEqual(code, 0)
        self.assertRegex(output.getvalue(), r"Pipeline run #\d+ from CSV: passages.csv: DONE")
        self.assertIn("Dry run: nothing was saved.", output.getvalue())
        self.assertTrue((self.output_dir / "last_run.json").exists())


class StageReportTests(unittest.TestCase):
    def test_to_dict_includes_rejected_count(self):
        report = StageReport(name="Clean", rejected=[{"row": 1}])
        self.assertEqual(report.to_dict()["rejected_count"], 1)
        self.assertEqual(report.status, "pending")


if __name__ == "__main__":
    unittest.main()
