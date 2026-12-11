"""Free Dictionary API (https://dictionaryapi.dev): definitions of words a student mistyped."""

import re

from .errors import InvalidWordError, ServiceUnavailableError, WordNotFoundError
from .http_client import CachedJsonClient

WORD_PATTERN = re.compile(r"^[A-Za-z][A-Za-z'-]{0,39}$")
MAX_MEANINGS = 3
MAX_DEFINITIONS = 2


class DictionaryService(CachedJsonClient):
    name = "The dictionary service"

    def __init__(self, base_url="https://api.dictionaryapi.dev/api/v2/entries/en", **kwargs):
        kwargs.setdefault("ttl", 24 * 3600)
        super().__init__(base_url, **kwargs)
        self._not_found = set()

    def handle_status(self, response, path):
        if response.status_code == 404:
            raise WordNotFoundError(f'No definition found for "{path.strip("/")}".')
        super().handle_status(response, path)

    def parse(self, data):
        if not isinstance(data, list) or not data or not isinstance(data[0], dict):
            raise ServiceUnavailableError("The dictionary service sent an answer we could not read.")
        entry = data[0]
        audio = next(
            (item.get("audio") for item in entry.get("phonetics", []) if isinstance(item, dict) and item.get("audio")),
            None,
        )
        meanings = []
        for meaning in entry.get("meanings", [])[:MAX_MEANINGS]:
            definitions = [
                {"definition": item.get("definition", ""), "example": item.get("example")}
                for item in meaning.get("definitions", [])[:MAX_DEFINITIONS]
                if item.get("definition")
            ]
            if definitions:
                meanings.append({"part_of_speech": meaning.get("partOfSpeech", ""), "definitions": definitions})
        return {
            "word": entry.get("word", ""),
            "phonetic": entry.get("phonetic") or "",
            "audio": audio,
            "meanings": meanings,
        }

    def lookup(self, word):
        word = (word or "").strip()
        if not WORD_PATTERN.match(word):
            raise InvalidWordError("Enter a single English word (letters only, up to 40 characters).")
        word = word.lower()
        if word in self._not_found:
            raise WordNotFoundError(f'No definition found for "{word}".')
        try:
            return self.get_json(f"/{word}")
        except WordNotFoundError:
            self._not_found.add(word)
            raise
