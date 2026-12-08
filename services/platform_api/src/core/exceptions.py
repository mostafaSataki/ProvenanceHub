"""Core domain exceptions."""


class PlatformError(Exception):
    """Base exception for platform domain errors."""

    def __init__(self, message: str, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class ImmutabilityViolationError(PlatformError):
    """Raised when an update or deletion is attempted on an immutable/frozen asset."""


class StateTransitionError(PlatformError):
    """Raised when an invalid lifecycle state transition is attempted."""


class BadRequestError(PlatformError):
    """Raised when client input or state modification is invalid."""


class EntityNotFoundError(PlatformError):
    """Raised when a requested entity does not exist."""


NotFoundError = EntityNotFoundError


class EntityAlreadyExistsError(PlatformError):
    """Raised when an entity with unique constraints already exists."""


ConflictException = EntityAlreadyExistsError
ConflictError = EntityAlreadyExistsError


class AuthenticationError(PlatformError):
    """Raised when authentication credentials are missing, invalid, or expired."""


class PreconditionRequiredError(PlatformError):
    """Raised when an update precondition (such as updated_at) is required but missing."""


class MediaError(PlatformError):
    """Base exception for Model Card Media domain errors."""

    def __init__(self, message: str, code: str = "MEDIA_ERROR", status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class MediaInUseError(MediaError):
    """Raised when an attempt is made to delete media currently referenced in a saved card."""

    def __init__(
        self,
        message: str = "Cannot delete media: it is currently referenced by the saved Model Card.",
    ) -> None:
        super().__init__(message=message, code="MEDIA_IN_USE", status_code=409)


class InvalidMediaReferenceError(MediaError):
    """Raised when markdown contains invalid, cross-model, or non-ready media references."""

    def __init__(
        self,
        message: str = "Invalid or non-ready media referenced.",
        code: str = "INVALID_MEDIA_REFERENCE",
    ) -> None:
        super().__init__(message=message, code=code, status_code=422)


class MediaQuotaExceededError(MediaError):
    """Raised when an upload exceeds the model's media storage quota."""

    def __init__(self, message: str = "Media quota exceeded.") -> None:
        super().__init__(message=message, code="MEDIA_QUOTA_EXCEEDED", status_code=409)


class AuthorizationError(PlatformError):
    """Raised when user is not authorized to perform the operation."""


class ForbiddenError(AuthorizationError):
    """Raised when an authenticated user lacks required privileges or roles."""


class StorageError(PlatformError):
    """Base exception for object storage operations."""


class ObjectNotFoundError(StorageError):
    """Raised when an object key does not exist in target bucket."""


class BucketNotFoundError(StorageError):
    """Raised when target storage bucket does not exist."""


class BucketUnavailableError(StorageError):
    """Raised when storage endpoint or bucket is unreachable/connection error."""


class ChecksumMismatchError(StorageError):
    """Raised when calculated SHA-256 does not match expected checksum."""
