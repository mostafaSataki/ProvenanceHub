"""RFC 7807 Problem Details exception handlers for FastAPI application."""

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from services.platform_api.src.core.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BadRequestError,
    BucketNotFoundError,
    BucketUnavailableError,
    ChecksumMismatchError,
    EntityAlreadyExistsError,
    EntityNotFoundError,
    ImmutabilityViolationError,
    MediaError,
    ObjectNotFoundError,
    PreconditionRequiredError,
    StateTransitionError,
    StorageError,
)
from services.platform_api.src.schemas.problem_details import InvalidParam, ProblemDetails


def get_request_id(request: Request) -> str:
    """Retrieve request ID from state or header."""
    return getattr(request.state, "request_id", request.headers.get("X-Request-ID", ""))


def register_exception_handlers(app: FastAPI) -> None:
    """Register RFC 7807 problem details handlers on FastAPI application."""

    @app.exception_handler(BadRequestError)
    async def bad_request_handler(request: Request, exc: BadRequestError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/BAD_REQUEST",
            title="Bad Request",
            status=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(EntityNotFoundError)
    async def not_found_handler(request: Request, exc: EntityNotFoundError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/RESOURCE_NOT_FOUND",
            title="Resource Not Found",
            status=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(ObjectNotFoundError)
    async def object_not_found_handler(request: Request, exc: ObjectNotFoundError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/OBJECT_NOT_FOUND",
            title="Storage Object Not Found",
            status=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(BucketNotFoundError)
    async def bucket_not_found_handler(request: Request, exc: BucketNotFoundError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/BUCKET_NOT_FOUND",
            title="Storage Bucket Not Found",
            status=status.HTTP_404_NOT_FOUND,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(ChecksumMismatchError)
    async def checksum_mismatch_handler(
        request: Request, exc: ChecksumMismatchError
    ) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/CHECKSUM_MISMATCH",
            title="Checksum Mismatch",
            status=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(BucketUnavailableError)
    async def bucket_unavailable_handler(
        request: Request, exc: BucketUnavailableError
    ) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/STORAGE_UNAVAILABLE",
            title="Storage Endpoint Unavailable",
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(EntityAlreadyExistsError)
    async def already_exists_handler(
        request: Request, exc: EntityAlreadyExistsError
    ) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/RESOURCE_CONFLICT",
            title="Resource Conflict",
            status=status.HTTP_409_CONFLICT,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(StateTransitionError)
    async def state_transition_handler(request: Request, exc: StateTransitionError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/INVALID_STATE_TRANSITION",
            title="Invalid State Transition",
            status=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(ImmutabilityViolationError)
    async def immutability_handler(
        request: Request, exc: ImmutabilityViolationError
    ) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/IMMUTABILITY_VIOLATION",
            title="Immutability Violation",
            status=status.HTTP_400_BAD_REQUEST,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(AuthenticationError)
    async def authentication_handler(request: Request, exc: AuthenticationError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/UNAUTHORIZED",
            title="Authentication Failed",
            status=status.HTTP_401_UNAUTHORIZED,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(AuthorizationError)
    async def authorization_handler(request: Request, exc: AuthorizationError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/PERMISSION_DENIED",
            title="Permission Denied",
            status=status.HTTP_403_FORBIDDEN,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(PreconditionRequiredError)
    async def precondition_required_handler(
        request: Request, exc: PreconditionRequiredError
    ) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/PRECONDITION_REQUIRED",
            title="Precondition Required",
            status=status.HTTP_428_PRECONDITION_REQUIRED,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(MediaError)
    async def media_error_handler(request: Request, exc: MediaError) -> JSONResponse:
        problem = ProblemDetails(
            type=f"https://errors.platform.internal/{exc.code}",
            title=exc.code.replace("_", " ").title(),
            status=exc.status_code,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=exc.status_code, content=problem.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        invalid_params: list[InvalidParam] = []
        for err in exc.errors():
            loc = " -> ".join(str(p) for p in err.get("loc", []))
            msg = err.get("msg", "Invalid parameter")
            invalid_params.append(InvalidParam(name=loc, reason=msg))

        problem = ProblemDetails(
            type="https://errors.platform.internal/VALIDATION_ERROR",
            title="Validation Error",
            status=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Request validation failed. Check 'invalid_params' for details.",
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[p.model_dump() for p in invalid_params],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(StorageError)
    async def general_storage_handler(request: Request, exc: StorageError) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/STORAGE_ERROR",
            title="Storage Operation Error",
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=exc.message,
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        problem = ProblemDetails(
            type="https://errors.platform.internal/HTTP_ERROR",
            title="HTTP Error",
            status=exc.status_code,
            detail=str(exc.detail),
            instance=request.url.path,
            request_id=get_request_id(request),
            invalid_params=[],
        )
        return JSONResponse(status_code=problem.status, content=problem.model_dump(), headers=exc.headers)
