"""Typed errors for every way an ERPNext call can end other than success (CLAUDE.md failure handling).

Messages carry the doctype, document name, HTTP status, Frappe's exception class and Frappe's own user-facing
message. They never carry credentials, cookies, headers or request bodies.
"""

from __future__ import annotations


class ErpError(Exception):
    """Base class. `status` is the HTTP status (None when no response arrived); `exc_type` is Frappe's class name."""

    def __init__(self, message: str, *, status: int | None = None, exc_type: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.exc_type = exc_type


class TargetRefused(ErpError):
    """The target is not an allowed scratch site. Raised before any request or credential use."""


class WriteRefused(ErpError):
    """Keel never makes this write (User Permission, User, posted documents...). Raised before any request."""


class Transport(ErpError):
    """No usable HTTP response: connection refused, timeout, protocol error. Outcome of a write is UNKNOWN."""


class NotFound(ErpError):
    """HTTP 404 / DoesNotExistError."""


class PermissionDenied(ErpError):
    """HTTP 401/403 or Frappe PermissionError."""


class Conflict(ErpError):
    """Compare-and-set failed: the document changed since Keel read it (TimestampMismatchError, or Keel's own
    precondition check). Nothing was written by this call."""


class AlreadyExists(ErpError):
    """HTTP 409 / DuplicateEntryError."""


class ValidationFailed(ErpError):
    """Frappe rejected the document (HTTP 417 ValidationError and subclasses other than TimestampMismatchError)."""


class ServerError(ErpError):
    """HTTP 5xx. For a write, the outcome is UNKNOWN until read back (stage-1 row 14: a 500 can leave no trace)."""


class UnexpectedResponse(ErpError):
    """A response that does not have the shape Keel expects (not JSON, missing `data`, wrong type)."""


class ReadBackMismatch(ErpError):
    """The write call reported success, but reading the document back does not show the requested values
    (stage-1 gotcha: a child-table PUT with stale row ids returned 200 and wrote nothing). Lists field names only."""

    def __init__(self, message: str, *, fields: list[str]) -> None:
        super().__init__(message)
        self.fields = fields
