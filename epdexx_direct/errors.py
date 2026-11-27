"""Exceptions raised by :mod:`epdexx_direct`."""


class EpdexxError(Exception):
    """Base class for all errors raised by this package."""


class ShortLinkError(EpdexxError):
    """The short link could not be decoded into a valid URL."""


class FetchError(EpdexxError):
    """An HTTP request failed."""


class ReferrerBlockedError(FetchError):
    """The server rejected the request because of its referrer check."""


class DecodeError(EpdexxError):
    """The server response could not be decoded."""


class PasswordRequiredError(EpdexxError):
    """The directory is encrypted and needs a password."""
