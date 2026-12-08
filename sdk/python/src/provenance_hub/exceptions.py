"""Domain exceptions for ProvenanceHub Python SDK."""

from typing import Any


class ProvenanceHubError(Exception):
    """Base exception for all ProvenanceHub SDK operations."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ConfigurationError(ProvenanceHubError):
    """Raised when SDK configuration or required runtime variables are invalid or missing."""


class APIConnectionError(ProvenanceHubError):
    """Raised when communication with ProvenanceHub Platform API fails (timeout/network)."""


class APIResponseError(ProvenanceHubError):
    """Raised when the Platform API returns an HTTP error status code (4xx or 5xx)."""

    def __init__(
        self,
        message: str,
        status_code: int = 500,
        title: str = "API Error",
        detail: str | None = None,
        problem_type: str | None = None,
        invalid_params: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.title = title
        self.detail = detail or message
        self.problem_type = problem_type
        self.invalid_params = invalid_params or []

    def __str__(self) -> str:
        base = f"[{self.status_code}] {self.title}: {self.detail}"
        if self.invalid_params:
            base += f" | Invalid params: {self.invalid_params}"
        return base


class ActiveRunError(ProvenanceHubError):
    """Raised when an operation is attempted with no active run or conflicting active runs."""


class ArtifactError(ProvenanceHubError):
    """Raised when an artifact file cannot be read, does not exist, or hashing fails."""
