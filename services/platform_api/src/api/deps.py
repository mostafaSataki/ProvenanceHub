"""FastAPI dependency providers for database, security, and services."""

import hashlib
import uuid
from datetime import UTC, datetime

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.db import get_db_session
from services.platform_api.src.core.exceptions import AuthenticationError, ForbiddenError
from services.platform_api.src.models.enums import UserRole
from services.platform_api.src.models.user import ApiToken, User
from services.platform_api.src.services.approval_service import ApprovalService
from services.platform_api.src.services.audit_service import AuditService
from services.platform_api.src.services.auth_service import AuthService
from services.platform_api.src.services.backup_service import BackupService
from services.platform_api.src.services.dataset_service import DatasetService
from services.platform_api.src.services.evaluation_service import EvaluationService
from services.platform_api.src.services.lakefs_service import LakeFSService
from services.platform_api.src.services.ldap_service import LDAPService
from services.platform_api.src.services.lineage_service import LineageService
from services.platform_api.src.services.mlflow_service import MLflowService
from services.platform_api.src.services.model_card_media_service import ModelCardMediaService
from services.platform_api.src.services.model_service import ModelService
from services.platform_api.src.services.policy_service import PolicyService
from services.platform_api.src.services.profile_service import ProfileService
from services.platform_api.src.services.role_service import RoleService
from services.platform_api.src.services.storage_service import StorageService
from services.platform_api.src.services.taxonomy_service import TaxonomyService
from services.platform_api.src.services.team_service import TeamService
from services.platform_api.src.services.training_run_service import TrainingRunService
from services.platform_api.src.services.user_service import UserService

_storage_service: StorageService | None = None
_mlflow_service: MLflowService | None = None
_lakefs_service: LakeFSService | None = None
_ldap_service: LDAPService | None = None


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    x_user_id: str | None = Header(None, alias="X-User-ID"),
    authorization: str | None = Header(None, alias="Authorization"),
) -> User:
    """Resolve authenticated user from Bearer JWT token, API token, or X-User-ID header."""
    raw_token: str | None = None

    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization[7:].strip()
    elif x_user_id:
        raw_token = x_user_id.strip()

    if raw_token:
        # 1. Check personal API token (prefix 'sov_')
        if raw_token.startswith("sov_"):
            token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
            stmt = select(ApiToken).where(ApiToken.token_hash == token_hash)
            res = await session.execute(stmt)
            api_token = res.scalar_one_or_none()
            if api_token is None:
                raise AuthenticationError("Invalid or unknown API token.")
            if api_token.is_revoked:
                raise AuthenticationError("API token has been revoked.")

            now_utc = datetime.now(UTC)
            token_exp = api_token.expires_at
            if token_exp.tzinfo is None:
                token_exp = token_exp.replace(tzinfo=UTC)
            if token_exp < now_utc:
                raise AuthenticationError("API token has expired.")

            api_token.last_used_at = now_utc
            session.add(api_token)
            await session.commit()

            user = await session.get(User, api_token.user_id)
            if not user or not user.is_active:
                raise AuthenticationError("User associated with API token is inactive or disabled.")
            return user

        # 2. Check if token is a JSON Web Token (3 segments separated by dots)
        if raw_token.count(".") == 2:
            auth_service = AuthService(session=session)
            claims = auth_service.verify_token(raw_token)
            user = await auth_service.get_or_create_user_from_claims(claims)
            if not user.is_active:
                raise AuthenticationError("User account is inactive or disabled.")
            return user

        # 3. Check if token is a direct user UUID
        try:
            user_uuid = uuid.UUID(raw_token)
            db_user = await session.get(User, user_uuid)
            if db_user:
                if not db_user.is_active:
                    raise AuthenticationError("User account is inactive or disabled.")
                return db_user
            if x_user_id:
                raise AuthenticationError(f"User with ID '{raw_token}' not found.")
        except ValueError as exc:
            raise AuthenticationError("Malformed authentication credentials.") from exc

    # 4. Fallback for internal test environments only when explicitly in test mode
    settings = get_settings()
    if settings.PLATFORM_ENV == "test":
        stmt = (
            select(User)
            .where(User.is_active.is_(True))
            .order_by((User.role == UserRole.ADMIN).desc(), User.created_at.asc())
            .limit(1)
        )
        res = await session.execute(stmt)
        dev_user = res.scalar_one_or_none()
        if dev_user:
            return dev_user

    raise AuthenticationError(
        "Valid authentication credentials (Bearer token or X-User-ID) required."
    )


async def get_strict_current_user(
    request: Request,
    session: AsyncSession = Depends(get_db_session),
    authorization: str | None = Header(None, alias="Authorization"),
) -> User:
    """Resolve authenticated user strictly from explicit Bearer JWT or API token.

    Rejects anonymous dev fallback, default user selection, raw UUIDs, query tokens, and X-User-ID.
    """
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthenticationError("Explicit Bearer authentication token required.")

    raw_token = authorization[7:].strip()
    if not raw_token:
        raise AuthenticationError("Bearer token cannot be empty.")

    # 1. Personal API token (prefix 'sov_')
    if raw_token.startswith("sov_"):
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        stmt = select(ApiToken).where(ApiToken.token_hash == token_hash)
        res = await session.execute(stmt)
        api_token = res.scalar_one_or_none()
        if api_token is None:
            raise AuthenticationError("Invalid or unknown API token.")
        if api_token.is_revoked:
            raise AuthenticationError("API token has been revoked.")

        now_utc = datetime.now(UTC)
        token_exp = api_token.expires_at
        if token_exp.tzinfo is None:
            token_exp = token_exp.replace(tzinfo=UTC)
        if token_exp < now_utc:
            raise AuthenticationError("API token has expired.")

        api_token.last_used_at = now_utc
        session.add(api_token)
        await session.commit()

        user = await session.get(User, api_token.user_id)
        if not user or not user.is_active:
            raise AuthenticationError("User associated with API token is inactive or disabled.")
        return user

    # 2. JSON Web Token (3 dot-separated segments)
    if raw_token.count(".") == 2:
        auth_service = AuthService(session=session)
        claims = auth_service.verify_token(raw_token)
        user = await auth_service.get_or_create_user_from_claims(claims)
        if not user.is_active:
            raise AuthenticationError("User account is inactive or disabled.")
        return user

    raise AuthenticationError(
        "Invalid authentication credentials format. Must be a valid Bearer JWT or sov_ API token."
    )


def require_roles(*roles: UserRole):
    """Dependency factory that verifies current user has one of the required roles."""

    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise ForbiddenError(
                f"User with role '{current_user.role.value}' does not have required permissions ({[r.value for r in roles]})."
            )
        return current_user

    return role_checker


require_admin = require_roles(UserRole.ADMIN)
require_approver = require_roles(UserRole.APPROVER, UserRole.ADMIN)
require_ml_engineer = require_roles(UserRole.ML_ENGINEER, UserRole.ADMIN)
require_auditor = require_roles(UserRole.AUDITOR, UserRole.ADMIN)


def get_storage_service() -> StorageService:
    """Dependency provider for StorageService."""
    global _storage_service
    if _storage_service is None:
        _storage_service = StorageService()
    return _storage_service


def get_model_service(
    session: AsyncSession = Depends(get_db_session),
    storage_service: StorageService | None = Depends(get_storage_service),
) -> ModelService:
    """Dependency provider for ModelService."""
    return ModelService(session, storage_service=storage_service)


def get_lakefs_service() -> LakeFSService:
    """Dependency provider for LakeFSService."""
    global _lakefs_service
    if _lakefs_service is None:
        _lakefs_service = LakeFSService()
    return _lakefs_service


def get_dataset_service(
    session: AsyncSession = Depends(get_db_session),
    lakefs_service: LakeFSService = Depends(get_lakefs_service),
    storage_service: StorageService = Depends(get_storage_service),
) -> DatasetService:
    """Dependency provider for DatasetService."""
    return DatasetService(session, lakefs_service=lakefs_service, storage_service=storage_service)


def get_mlflow_service() -> MLflowService:
    """Dependency provider for MLflowService."""
    global _mlflow_service
    if _mlflow_service is None:
        _mlflow_service = MLflowService()
    return _mlflow_service


def get_training_run_service(
    session: AsyncSession = Depends(get_db_session),
    mlflow_service: MLflowService = Depends(get_mlflow_service),
) -> TrainingRunService:
    """Dependency provider for TrainingRunService."""
    return TrainingRunService(session=session, mlflow_service=mlflow_service)


def get_lineage_service(
    session: AsyncSession = Depends(get_db_session),
) -> LineageService:
    """Dependency provider for LineageService."""
    return LineageService(session=session)


def get_policy_service(
    session: AsyncSession = Depends(get_db_session),
) -> PolicyService:
    """Dependency provider for PolicyService."""
    return PolicyService(session=session)


def get_evaluation_service(
    session: AsyncSession = Depends(get_db_session),
) -> EvaluationService:
    """Dependency provider for EvaluationService."""
    return EvaluationService(session=session)


def get_approval_service(
    session: AsyncSession = Depends(get_db_session),
    storage_service: StorageService = Depends(get_storage_service),
) -> ApprovalService:
    """Dependency provider for ApprovalService."""
    return ApprovalService(
        session=session,
        storage_service=storage_service,
    )


def get_ldap_service() -> LDAPService:
    """Dependency provider for LDAPService."""
    global _ldap_service
    if _ldap_service is None:
        _ldap_service = LDAPService()
    return _ldap_service


def get_auth_service(
    session: AsyncSession = Depends(get_db_session),
    ldap_service: LDAPService = Depends(get_ldap_service),
) -> AuthService:
    """Dependency provider for AuthService."""
    return AuthService(session=session, ldap_service=ldap_service)


def get_team_service(
    session: AsyncSession = Depends(get_db_session),
) -> TeamService:
    """Dependency provider for TeamService."""
    return TeamService(session=session)


def get_audit_service(
    session: AsyncSession = Depends(get_db_session),
) -> AuditService:
    """Dependency provider for AuditService."""
    return AuditService(session=session)


def get_backup_service(
    session: AsyncSession = Depends(get_db_session),
    storage_service: StorageService = Depends(get_storage_service),
) -> BackupService:
    """Dependency provider for BackupService."""
    return BackupService(session=session, storage_service=storage_service)


def get_profile_service(
    session: AsyncSession = Depends(get_db_session),
) -> ProfileService:
    """Dependency provider for ProfileService."""
    return ProfileService(session=session)


def get_user_service(
    session: AsyncSession = Depends(get_db_session),
) -> UserService:
    """Dependency provider for UserService."""
    return UserService(session=session)


def get_role_service(
    session: AsyncSession = Depends(get_db_session),
) -> RoleService:
    """Dependency provider for RoleService."""
    return RoleService(session=session)


def get_taxonomy_service(
    session: AsyncSession = Depends(get_db_session),
) -> TaxonomyService:
    """Dependency provider for TaxonomyService."""
    return TaxonomyService(session=session)


def get_model_card_media_service(
    session: AsyncSession = Depends(get_db_session),
    storage_service: StorageService = Depends(get_storage_service),
) -> ModelCardMediaService:
    """Dependency provider for ModelCardMediaService."""
    return ModelCardMediaService(session=session, storage_service=storage_service)

