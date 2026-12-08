"""Pure Python lightweight JWT encoder and decoder with zero external dependencies."""

import base64
import hashlib
import hmac
import json
import time
from typing import Any, cast


class InvalidTokenError(Exception):
    """Raised when a JWT is malformed, has an invalid signature, or fails validation."""


class ExpiredTokenError(InvalidTokenError):
    """Raised when a JWT has expired."""


def _base64url_encode(data: bytes) -> str:
    """Encode bytes to Base64URL string without padding."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _base64url_decode(data: str) -> bytes:
    """Decode Base64URL string with optional padding."""
    padding_needed = 4 - (len(data) % 4)
    if padding_needed and padding_needed != 4:
        data += "=" * padding_needed
    return base64.urlsafe_b64decode(data.encode("ascii"))


def encode_jwt(
    payload: dict[str, Any],
    secret_key: str,
    algorithm: str = "HS256",
    expires_in: int | None = 3600,
) -> str:
    """Encode and sign payload as a JSON Web Token (JWT).

    Args:
        payload: Dictionary of claims to include in the token payload.
        secret_key: Secret key string for HMAC signing.
        algorithm: Signing algorithm (currently supports HS256).
        expires_in: Lifetime of the token in seconds. If provided, sets 'exp' and 'iat'.

    Returns:
        Encoded and signed JWT string (header.payload.signature).
    """
    if algorithm != "HS256":
        raise InvalidTokenError(f"Unsupported algorithm: {algorithm}. Only HS256 is supported.")

    header = {
        "alg": algorithm,
        "typ": "JWT",
    }

    now = int(time.time())
    token_claims = dict(payload)
    if "iat" not in token_claims:
        token_claims["iat"] = now
    if expires_in is not None and "exp" not in token_claims:
        token_claims["exp"] = now + expires_in

    header_json = json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_json = json.dumps(token_claims, separators=(",", ":"), sort_keys=True).encode("utf-8")

    header_b64 = _base64url_encode(header_json)
    payload_b64 = _base64url_encode(payload_json)

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    signature = hmac.new(secret_key.encode("utf-8"), signing_input, hashlib.sha256).digest()
    signature_b64 = _base64url_encode(signature)

    return f"{header_b64}.{payload_b64}.{signature_b64}"


def decode_jwt_unverified(token: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Decode JWT header and payload without verifying signature or expiration."""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise InvalidTokenError(f"Malformed JWT token: expected 3 segments, got {len(parts)}.")

    try:
        header_raw = _base64url_decode(parts[0])
        header = json.loads(header_raw.decode("utf-8"))
    except Exception as exc:
        raise InvalidTokenError(f"Invalid token header: {exc}") from exc

    try:
        payload_raw = _base64url_decode(parts[1])
        payload = json.loads(payload_raw.decode("utf-8"))
    except Exception as exc:
        raise InvalidTokenError(f"Invalid token payload: {exc}") from exc

    return header, payload


def decode_jwt(
    token: str,
    secret_key: str,
    verify_exp: bool = True,
    algorithms: list[str] | None = None,
    issuer: str | None = None,
    audience: str | None = None,
) -> dict[str, Any]:
    """Decode and cryptographically verify a JSON Web Token (JWT).

    Args:
        token: JWT string to verify.
        secret_key: Secret key string used for HMAC signing.
        verify_exp: Whether to verify token expiration claim 'exp'.
        algorithms: Allowed algorithms (defaults to ['HS256']).
        issuer: Expected 'iss' claim value if validation is required.
        audience: Expected 'aud' claim value if validation is required.

    Returns:
        Verified payload claims dictionary.

    Raises:
        InvalidTokenError: If token is malformed, algorithm is rejected, or signature fails.
        ExpiredTokenError: If token has expired.
    """
    if algorithms is None:
        algorithms = ["HS256"]

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise InvalidTokenError(f"Malformed JWT token: expected 3 segments, got {len(parts)}.")

    header_b64, payload_b64, signature_b64 = parts

    try:
        header_raw = _base64url_decode(header_b64)
        header = json.loads(header_raw.decode("utf-8"))
    except Exception as exc:
        raise InvalidTokenError(f"Invalid token header encoding: {exc}") from exc

    alg = header.get("alg")
    if alg not in algorithms:
        raise InvalidTokenError(
            f"Algorithm {alg!r} is not allowed. Allowed algorithms: {algorithms}"
        )

    try:
        signature_bytes = _base64url_decode(signature_b64)
    except Exception as exc:
        raise InvalidTokenError(f"Invalid signature encoding: {exc}") from exc

    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    expected_signature = hmac.new(
        secret_key.encode("utf-8"), signing_input, hashlib.sha256
    ).digest()

    if not hmac.compare_digest(signature_bytes, expected_signature):
        raise InvalidTokenError("Invalid token signature.")

    try:
        payload_raw = _base64url_decode(payload_b64)
        payload = json.loads(payload_raw.decode("utf-8"))
    except Exception as exc:
        raise InvalidTokenError(f"Invalid token payload encoding: {exc}") from exc

    now = time.time()
    if verify_exp and "exp" in payload:
        exp = payload["exp"]
        if isinstance(exp, (int, float)) and now > exp:
            raise ExpiredTokenError(f"Token expired at {exp} (current time {now}).")

    if issuer is not None and payload.get("iss") != issuer:
        raise InvalidTokenError(
            f"Invalid token issuer: expected {issuer}, got {payload.get('iss')}"
        )

    if audience is not None:
        aud = payload.get("aud")
        if isinstance(aud, list):
            if audience not in aud:
                raise InvalidTokenError(f"Invalid token audience: {audience} not in {aud}")
        elif aud != audience:
            raise InvalidTokenError(f"Invalid token audience: expected {audience}, got {aud}")

    return cast(dict[str, Any], payload)
