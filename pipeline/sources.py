"""Input sources for the Acquire stage. Each source class shares the same read() interface."""

import csv
import io
import json
import os

from .errors import AcquireError

REQUIRED_COLUMNS = ("title", "level", "content")


class PassageSource:
    """Base class: read() returns a list of raw row dictionaries."""

    label = "source"

    def read(self):
        raise NotImplementedError

    def describe(self):
        return self.label


class CsvSource(PassageSource):
    """Rows from a CSV file path or an uploaded file's text."""

    label = "CSV file"

    def __init__(self, path=None, text=None, name=None):
        if path is None and text is None:
            raise ValueError("CsvSource needs a path or some text.")
        self.path = path
        self.text = text
        self.name = name or (os.path.basename(path) if path else "upload.csv")

    def describe(self):
        return f"CSV: {self.name}"

    def _open_text(self):
        if self.text is not None:
            return io.StringIO(self.text)
        try:
            return open(self.path, encoding="utf-8-sig", newline="")
        except OSError as exc:
            raise AcquireError(f"Could not open {self.path}: {exc.strerror}") from exc

    def read(self):
        handle = self._open_text()
        try:
            reader = csv.DictReader(handle)
            columns = [column.strip().lower() for column in (reader.fieldnames or [])]
            missing = [column for column in REQUIRED_COLUMNS if column not in columns]
            if missing:
                raise AcquireError(f"The CSV is missing the column(s): {', '.join(missing)}")
            rows = []
            for number, raw in enumerate(reader, start=2):
                row = {(key or "").strip().lower(): (value or "") for key, value in raw.items()}
                rows.append(
                    {
                        "row": number,
                        "title": row.get("title", ""),
                        "level": row.get("level", ""),
                        "content": row.get("content", ""),
                        "attribution": row.get("attribution", "") or None,
                        "source": "csv",
                    }
                )
            return rows
        except csv.Error as exc:
            raise AcquireError(f"The CSV file could not be read: {exc}") from exc
        finally:
            handle.close()


class JsonSource(PassageSource):
    """Rows from a JSON file (a list of objects) or an already-loaded list."""

    label = "JSON"

    def __init__(self, path=None, rows=None, name=None):
        if path is None and rows is None:
            raise ValueError("JsonSource needs a path or a list of rows.")
        self.path = path
        self.rows = rows
        self.name = name or (os.path.basename(path) if path else "request body")

    def describe(self):
        return f"JSON: {self.name}"

    def read(self):
        data = self.rows
        if data is None:
            try:
                with open(self.path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except OSError as exc:
                raise AcquireError(f"Could not open {self.path}: {exc.strerror}") from exc
            except json.JSONDecodeError as exc:
                raise AcquireError(f"{self.name} is not valid JSON (line {exc.lineno}).") from exc
        if not isinstance(data, list):
            raise AcquireError("The JSON input must be a list of passages.")
        rows = []
        for number, item in enumerate(data, start=1):
            item = item if isinstance(item, dict) else {}
            rows.append(
                {
                    "row": number,
                    "title": item.get("title", ""),
                    "level": item.get("level", ""),
                    "content": item.get("content", ""),
                    "attribution": item.get("attribution") or None,
                    "source": "json",
                }
            )
        return rows


class ZenQuotesSource(PassageSource):
    """Quotes from the ZenQuotes API, turned into practice passages."""

    label = "ZenQuotes API"

    def __init__(self, service, limit=20):
        self.service = service
        self.limit = limit

    def describe(self):
        return "ZenQuotes API"

    def read(self):
        from services.errors import ServiceError

        try:
            quotes = self.service.fetch_quotes(self.limit)
        except ServiceError as exc:
            raise AcquireError(str(exc)) from exc
        rows = []
        for number, quote in enumerate(quotes, start=1):
            author = quote.get("author") or "Unknown"
            rows.append(
                {
                    "row": number,
                    "title": f"Quote by {author}",
                    "level": "",
                    "content": quote.get("text", ""),
                    "attribution": author,
                    "source": "zenquotes",
                }
            )
        return rows
