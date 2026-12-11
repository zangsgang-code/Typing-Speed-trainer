"""External API clients. Every HTTP call is replaced with unittest.mock.patch, so no test uses the network."""

import os
import unittest
from unittest import mock

import requests

import services
from services import DictionaryService, ZenQuotesService
from services.errors import InvalidWordError, ServiceError, ServiceUnavailableError, WordNotFoundError
from services.http_client import CachedJsonClient

GET = "services.http_client.requests.get"

DICTIONARY_ANSWER = [
    {
        "word": "keyboard",
        "phonetic": "/ˈkiːbɔːd/",
        "phonetics": [{"text": "/x/", "audio": ""}, {"audio": "https://example.test/keyboard.mp3"}],
        "meanings": [
            {
                "partOfSpeech": "noun",
                "definitions": [
                    {"definition": "A set of keys used to type.", "example": "She typed on the keyboard."},
                    {"definition": "A musical instrument with keys."},
                    {"definition": "A third definition that is cut off."},
                ],
            },
            {"partOfSpeech": "verb", "definitions": [{"definition": "To type text."}]},
            {"partOfSpeech": "empty", "definitions": [{"definition": ""}]},
        ],
    }
]

QUOTES_ANSWER = [
    {"q": "Practice makes progress.", "a": "Ada Lovelace", "h": "<blockquote>...</blockquote>"},
    {"q": "Slow is smooth, smooth is fast.", "a": ""},
    {"q": "", "a": "Nobody"},
    "not a quote",
    {"q": "Too many requests. Obtain an auth key for unlimited access.", "a": "zenquotes.io"},
]


def response(status=200, payload=None, json_error=False):
    fake = mock.Mock()
    fake.status_code = status
    if json_error:
        fake.json.side_effect = ValueError("bad json")
    else:
        fake.json.return_value = payload
    if status >= 400:
        fake.raise_for_status.side_effect = requests.HTTPError(f"{status} error")
    else:
        fake.raise_for_status.return_value = None
    return fake


class DictionaryServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = DictionaryService(timeout=2)

    def test_lookup_parses_the_answer(self):
        with mock.patch(GET, return_value=response(payload=DICTIONARY_ANSWER)) as get:
            entry = self.service.lookup("Keyboard")
        get.assert_called_once()
        url = get.call_args.args[0]
        self.assertEqual(url, "https://api.dictionaryapi.dev/api/v2/entries/en/keyboard")
        self.assertEqual(get.call_args.kwargs["timeout"], 2)
        self.assertEqual(entry["word"], "keyboard")
        self.assertEqual(entry["audio"], "https://example.test/keyboard.mp3")
        self.assertEqual([m["part_of_speech"] for m in entry["meanings"]], ["noun", "verb"])
        self.assertEqual(len(entry["meanings"][0]["definitions"]), 2)
        self.assertEqual(entry["meanings"][0]["definitions"][0]["example"], "She typed on the keyboard.")

    def test_answers_are_cached(self):
        with mock.patch(GET, return_value=response(payload=DICTIONARY_ANSWER)) as get:
            self.service.lookup("keyboard")
            self.service.lookup("KEYBOARD")
        self.assertEqual(get.call_count, 1)
        self.assertEqual(self.service.calls, 1)
        self.assertEqual(len(self.service.cached_keys()), 1)
        self.service.clear_cache()
        self.assertEqual(self.service.cached_keys(), [])

    def test_cache_expires_after_ttl(self):
        now = [1000.0]
        service = DictionaryService(ttl=60, clock=lambda: now[0])
        with mock.patch(GET, return_value=response(payload=DICTIONARY_ANSWER)) as get:
            service.lookup("keyboard")
            now[0] += 60
            service.lookup("keyboard")
            now[0] += 1
            service.lookup("keyboard")
        self.assertEqual(get.call_count, 2)

    def test_unknown_word_raises_word_not_found_and_is_remembered(self):
        with mock.patch(GET, return_value=response(status=404, payload={"title": "No Definitions Found"})) as get:
            with self.assertRaises(WordNotFoundError):
                self.service.lookup("qwzx")
            with self.assertRaises(WordNotFoundError):
                self.service.lookup("qwzx")
        self.assertEqual(get.call_count, 1)

    def test_invalid_words_never_reach_the_api(self):
        with mock.patch(GET) as get:
            for word in ("", "two words", "abc123", "x" * 41, "<script>", None):
                with self.subTest(word=word):
                    with self.assertRaises(InvalidWordError):
                        self.service.lookup(word)
        get.assert_not_called()

    def test_word_length_boundary(self):
        with mock.patch(GET, return_value=response(payload=DICTIONARY_ANSWER)):
            self.service.lookup("a")
            self.service.lookup("a" * 40)
            self.service.lookup("well-known")
            self.service.lookup("don't")

    def test_timeout_gives_a_friendly_error(self):
        with mock.patch(GET, side_effect=requests.Timeout()):
            with self.assertRaisesRegex(ServiceUnavailableError, "took too long"):
                self.service.lookup("keyboard")

    def test_connection_error_gives_a_friendly_error(self):
        with mock.patch(GET, side_effect=requests.ConnectionError()):
            with self.assertRaisesRegex(ServiceUnavailableError, "not reachable"):
                self.service.lookup("keyboard")

    def test_server_error_and_rate_limit(self):
        with mock.patch(GET, return_value=response(status=500)):
            with self.assertRaises(ServiceUnavailableError):
                self.service.lookup("keyboard")
        with mock.patch(GET, return_value=response(status=429)):
            with self.assertRaisesRegex(ServiceUnavailableError, "rate limit"):
                self.service.lookup("keyboard")

    def test_unreadable_answers(self):
        for answer in ({"not": "a list"}, [], ["text"]):
            with self.subTest(answer=answer):
                with mock.patch(GET, return_value=response(payload=answer)):
                    with self.assertRaisesRegex(ServiceUnavailableError, "could not read"):
                        self.service.lookup("keyboard")
        with mock.patch(GET, return_value=response(json_error=True)):
            with self.assertRaisesRegex(ServiceUnavailableError, "could not read"):
                self.service.lookup("keyboard")

    def test_failures_are_not_cached(self):
        with mock.patch(GET, side_effect=requests.Timeout()):
            with self.assertRaises(ServiceUnavailableError):
                self.service.lookup("keyboard")
        with mock.patch(GET, return_value=response(payload=DICTIONARY_ANSWER)):
            self.assertEqual(self.service.lookup("keyboard")["word"], "keyboard")


class ZenQuotesServiceTests(unittest.TestCase):
    def setUp(self):
        self.service = ZenQuotesService(timeout=3)

    def test_fetch_quotes_keeps_real_quotes_only(self):
        with mock.patch(GET, return_value=response(payload=QUOTES_ANSWER)) as get:
            quotes = self.service.fetch_quotes(10)
        self.assertEqual(get.call_args.args[0], "https://zenquotes.io/api/quotes")
        self.assertEqual(
            quotes,
            [
                {"text": "Practice makes progress.", "author": "Ada Lovelace"},
                {"text": "Slow is smooth, smooth is fast.", "author": "Unknown"},
            ],
        )

    def test_limit_is_clamped(self):
        many = [{"q": f"Quote number {n}.", "a": "Author"} for n in range(60)]
        with mock.patch(GET, return_value=response(payload=many)):
            self.assertEqual(len(self.service.fetch_quotes(0)), 1)
            self.assertEqual(len(self.service.fetch_quotes(1)), 1)
            self.assertEqual(len(self.service.fetch_quotes(50)), 50)
            self.assertEqual(len(self.service.fetch_quotes(500)), 50)

    def test_rate_limit_message_alone_is_an_error(self):
        only_warning = [QUOTES_ANSWER[-1]]
        with mock.patch(GET, return_value=response(payload=only_warning)):
            with self.assertRaisesRegex(ServiceUnavailableError, "busy"):
                self.service.fetch_quotes()

    def test_bad_answer_and_timeout(self):
        with mock.patch(GET, return_value=response(payload={"error": "x"})):
            with self.assertRaises(ServiceUnavailableError):
                self.service.fetch_quotes()
        with mock.patch(GET, side_effect=requests.Timeout()):
            with self.assertRaisesRegex(ServiceUnavailableError, "quotes service took too long"):
                self.service.fetch_quotes()


class ServiceClassTests(unittest.TestCase):
    def test_subclasses_override_parse(self):
        self.assertIsNot(DictionaryService.parse, CachedJsonClient.parse)
        self.assertIsNot(ZenQuotesService.parse, CachedJsonClient.parse)
        self.assertIs(DictionaryService.get_json, CachedJsonClient.get_json)
        self.assertEqual(CachedJsonClient("https://example.test/").parse({"a": 1}), {"a": 1})
        self.assertEqual(CachedJsonClient("https://example.test/").base_url, "https://example.test")

    def test_cache_is_private(self):
        client = CachedJsonClient("https://example.test")
        self.assertFalse(hasattr(client, "__cache"))
        self.assertTrue(hasattr(client, "_CachedJsonClient__cache"))

    def test_custom_exceptions(self):
        for exception, status in (
            (ServiceUnavailableError("x"), 503),
            (WordNotFoundError("x"), 404),
            (InvalidWordError("x"), 400),
        ):
            with self.subTest(exception=type(exception).__name__):
                self.assertEqual(exception.status_code, status)
                with self.assertRaises(ServiceError):
                    raise exception
        with self.assertRaises(ValueError):
            raise InvalidWordError("also a ValueError")

    def test_shared_instances_use_the_timeout_setting(self):
        services.reset_services()
        self.addCleanup(services.reset_services)
        with mock.patch.dict(os.environ, {"TYPETRACK_API_TIMEOUT": "1.5"}):
            self.assertEqual(services.get_dictionary_service().timeout, 1.5)
            self.assertIs(services.get_dictionary_service(), services.get_dictionary_service())
        services.reset_services()
        with mock.patch.dict(os.environ, {"TYPETRACK_API_TIMEOUT": "soon"}):
            self.assertEqual(services.get_quotes_service().timeout, 5.0)


if __name__ == "__main__":
    unittest.main()
