"""The only Keel package that talks to ERPNext: REST client, typed errors, compare-and-set writes."""

from keel_erpnext.client import (
    NEVER_WRITTEN,
    READ_METHODS,
    WRITE_METHODS,
    ErpClient,
    PasswordAuth,
    Precondition,
    TokenAuth,
    mismatched_fields,
)
from keel_erpnext.errors import (
    AlreadyExists,
    Conflict,
    ErpError,
    NotFound,
    PermissionDenied,
    ReadBackMismatch,
    ServerError,
    TargetRefused,
    Transport,
    UnexpectedResponse,
    ValidationFailed,
    WriteRefused,
)
from keel_erpnext.target import ScratchTarget, scratch

__all__ = [
    "NEVER_WRITTEN",
    "READ_METHODS",
    "WRITE_METHODS",
    "AlreadyExists",
    "Conflict",
    "ErpClient",
    "ErpError",
    "NotFound",
    "PasswordAuth",
    "PermissionDenied",
    "Precondition",
    "ReadBackMismatch",
    "ScratchTarget",
    "ServerError",
    "TargetRefused",
    "TokenAuth",
    "Transport",
    "UnexpectedResponse",
    "ValidationFailed",
    "WriteRefused",
    "mismatched_fields",
    "scratch",
]
