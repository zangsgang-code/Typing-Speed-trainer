"""Services that talk to external APIs. One shared instance of each keeps its cache."""

import os

from .dictionary import DictionaryService
from .errors import InvalidWordError, ServiceError, ServiceUnavailableError, WordNotFoundError
from .quotes import ATTRIBUTION_URL, ZenQuotesService

_dictionary = None
_quotes = None


def _timeout():
    try:
        return float(os.environ.get("TYPETRACK_API_TIMEOUT", "5"))
    except ValueError:
        return 5.0


def get_dictionary_service():
    global _dictionary
    if _dictionary is None:
        _dictionary = DictionaryService(timeout=_timeout())
    return _dictionary


def get_quotes_service():
    global _quotes
    if _quotes is None:
        _quotes = ZenQuotesService(timeout=_timeout())
    return _quotes


def reset_services():
    global _dictionary, _quotes
    _dictionary = None
    _quotes = None


__all__ = [
    "ATTRIBUTION_URL",
    "DictionaryService",
    "InvalidWordError",
    "ServiceError",
    "ServiceUnavailableError",
    "WordNotFoundError",
    "ZenQuotesService",
    "get_dictionary_service",
    "get_quotes_service",
    "reset_services",
]
