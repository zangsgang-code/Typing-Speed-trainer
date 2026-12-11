"""Custom exceptions for calls to external APIs."""


class ServiceError(Exception):
    """Base class: something went wrong while talking to an external API."""

    status_code = 503


class ServiceUnavailableError(ServiceError):
    """The API timed out, refused the request, rate-limited us or sent bad data."""

    status_code = 503


class WordNotFoundError(ServiceError):
    """The dictionary has no entry for the requested word."""

    status_code = 404


class InvalidWordError(ServiceError, ValueError):
    """The word is empty, too long or contains characters a dictionary cannot look up."""

    status_code = 400
