"""Business service for Dynamic Role Definition, Permission Matrix inspection, and Custom Roles."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.platform_api.src.core.exceptions import (
    ConflictException,
    EntityNotFoundError,
)
from services.platform_api.src.core.security.rbac import (
    Action,
    remove_dynamic_role,
    set_dynamic_role_permissions,
)
from services.platform_api.src.models.enums import AuditAction, UserRole
from services.platform_api.src.models.role import RoleDefinition
from services.platform_api.src.models.user import User
from services.platform_api.src.schemas.role import (
    PermissionDescriptor,
    RoleCreate,
    RoleRead,
    RoleUpdate,
)
from services.platform_api.src.services.audit_service import AuditService

ALL_ACTIONS_DESCRIPTORS: list[PermissionDescriptor] = [
    PermissionDescriptor(
        action=Action.CREATE_MODEL.value,
        label="Create Model Repositories",
        category="Models & Artifacts",
        description="Register and create new foundation or fine-tuned model entities in the catalog.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_MODEL_VERSION.value,
        label="Version Model Checkpoints",
        category="Models & Artifacts",
        description="Upload and register new model weight checkpoints, architecture metadata, and safetensors.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_DATASET.value,
        label="Create Datasets",
        category="Datasets & LakeFS",
        description="Create enterprise dataset catalogs and LakeFS storage repositories.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_DATASET_VERSION.value,
        label="Commit Dataset Versions",
        category="Datasets & LakeFS",
        description="Commit Parquet/Arrow shards, partition manifests, and cryptographic checksums.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_RUN.value,
        label="Launch Training Runs",
        category="Training & Execution",
        description="Schedule and execute distributed multi-GPU training, fine-tuning, and telemetry runs.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_EVALUATION.value,
        label="Run Model Evaluations",
        category="Governance & Quality",
        description="Execute benchmark evaluations against standardized tasks and safety tests.",
    ),
    PermissionDescriptor(
        action=Action.REQUEST_APPROVAL.value,
        label="Request Gate Approval",
        category="Governance & Quality",
        description="Submit trained and evaluated models to the production promotion approval pipeline.",
    ),
    PermissionDescriptor(
        action=Action.DECIDE_APPROVAL.value,
        label="Decide Approvals (Gatekeeper)",
        category="Governance & Quality",
        description="Authorize or reject production promotions with cryptographic gatekeeping signature.",
    ),
    PermissionDescriptor(
        action=Action.PROMOTE_MODEL.value,
        label="Promote & Deploy Model",
        category="Governance & Quality",
        description="Promote validated models to RELEASED and DEPLOYED operational lifecycle states.",
    ),
    PermissionDescriptor(
        action=Action.MANAGE_TEAM.value,
        label="Manage Team Members",
        category="Organization & Access",
        description="Add, remove, or modify roles of users within assigned enterprise teams.",
    ),
    PermissionDescriptor(
        action=Action.CREATE_PROJECT.value,
        label="Create Projects",
        category="Organization & Access",
        description="Provision new organizational AI projects, isolation boundaries, and workspaces.",
    ),
]

# Standard System Roles initial permissions seed
DEFAULT_SYSTEM_ROLES: list[dict[str, Any]] = [
    {
        "name": UserRole.ADMIN.value,
        "display_name": "Administrator",
        "description": "Universal superuser with unrestricted access across all platform capabilities, users, and infrastructure.",
        "is_system": True,
        "permissions": [a.value for a in Action],
    },
    {
        "name": UserRole.PLATFORM_ENGINEER.value,
        "display_name": "Platform Engineer",
        "description": "Infrastructure and cluster administrator managing deployments, pipelines, storage, and projects.",
        "is_system": True,
        "permissions": [
            Action.CREATE_MODEL.value,
            Action.CREATE_MODEL_VERSION.value,
            Action.CREATE_DATASET.value,
            Action.CREATE_DATASET_VERSION.value,
            Action.CREATE_RUN.value,
            Action.CREATE_EVALUATION.value,
            Action.REQUEST_APPROVAL.value,
            Action.PROMOTE_MODEL.value,
            Action.MANAGE_TEAM.value,
            Action.CREATE_PROJECT.value,
        ],
    },
    {
        "name": UserRole.ML_ENGINEER.value,
        "display_name": "ML Engineer",
        "description": "Core practitioner training models, submitting evaluation runs, and versioning checkpoints.",
        "is_system": True,
        "permissions": [
            Action.CREATE_MODEL.value,
            Action.CREATE_MODEL_VERSION.value,
            Action.CREATE_DATASET.value,
            Action.CREATE_DATASET_VERSION.value,
            Action.CREATE_RUN.value,
            Action.CREATE_EVALUATION.value,
            Action.REQUEST_APPROVAL.value,
            Action.CREATE_PROJECT.value,
        ],
    },
    {
        "name": UserRole.DATA_ENGINEER.value,
        "display_name": "Data Engineer",
        "description": "Specialist curating datasets, managing LakeFS repositories, and versioning training shards.",
        "is_system": True,
        "permissions": [
            Action.CREATE_DATASET.value,
            Action.CREATE_DATASET_VERSION.value,
            Action.CREATE_PROJECT.value,
        ],
    },
    {
        "name": UserRole.APPROVER.value,
        "display_name": "Governance Approver",
        "description": "Quality and compliance officer with gatekeeping authority to review and approve production releases.",
        "is_system": True,
        "permissions": [
            Action.CREATE_EVALUATION.value,
            Action.DECIDE_APPROVAL.value,
            Action.PROMOTE_MODEL.value,
        ],
    },
    {
        "name": UserRole.OPERATOR.value,
        "display_name": "Deployment Operator",
        "description": "Operations engineer responsible for promoting approved models and managing live deployment serving.",
        "is_system": True,
        "permissions": [
            Action.PROMOTE_MODEL.value,
        ],
    },
    {
        "name": UserRole.AUDITOR.value,
        "display_name": "Security Auditor",
        "description": "Compliance and security inspector with read-only access to tamper-evident audit trail logs.",
        "is_system": True,
        "permissions": [],
    },
    {
        "name": UserRole.VIEWER.value,
        "display_name": "Viewer",
        "description": "Read-only observer permitted to browse model catalogs and documentation without write access.",
        "is_system": True,
        "permissions": [],
    },
]


class RoleService:
    """Service managing role definitions, dynamic permissions, and RBAC matrix updates."""

    def __init__(
        self,
        session: AsyncSession,
        audit_service: AuditService | None = None,
    ) -> None:
        self.session = session
        self.audit_service = audit_service or AuditService(session)

    async def ensure_default_roles(self) -> None:
        """Seed default system roles into database if not yet present."""
        stmt = select(func.count(RoleDefinition.id))
        res = await self.session.execute(stmt)
        count = res.scalar_one()
        if count == 0:
            now_utc = datetime.now(UTC)
            for r in DEFAULT_SYSTEM_ROLES:
                role_record = RoleDefinition(
                    name=r["name"],
                    display_name=r["display_name"],
                    description=r["description"],
                    is_system=r["is_system"],
                    permissions=r["permissions"],
                    created_at=now_utc,
                    updated_at=now_utc,
                )
                self.session.add(role_record)
            await self.session.commit()
        else:
            # Clean up obsolete actions from existing roles
            valid_actions = {a.value for a in Action}
            stmt_all = select(RoleDefinition)
            res_all = await self.session.execute(stmt_all)
            roles_to_update = False
            for role_def in res_all.scalars().all():
                if role_def.permissions:
                    filtered = [p for p in role_def.permissions if p in valid_actions]
                    if filtered != role_def.permissions:
                        role_def.permissions = filtered
                        role_def.updated_at = datetime.now(UTC)
                        roles_to_update = True
            if roles_to_update:
                await self.session.commit()

    async def list_roles(self) -> list[RoleRead]:
        """Retrieve all defined roles with user allocation counts."""
        await self.ensure_default_roles()

        stmt = select(RoleDefinition).order_by(
            RoleDefinition.is_system.desc(), RoleDefinition.name.asc()
        )
        res = await self.session.execute(stmt)
        roles = list(res.scalars().all())

        # Count users by role
        users_count_stmt = select(User.role, func.count(User.id)).group_by(User.role)
        counts_res = await self.session.execute(users_count_stmt)
        role_counts: dict[str, int] = {str(r): cnt for r, cnt in counts_res.all()}

        reads: list[RoleRead] = []
        for role_def in roles:
            set_dynamic_role_permissions(role_def.name, role_def.permissions or [])
            reads.append(
                RoleRead(
                    id=role_def.id,
                    name=role_def.name,
                    display_name=role_def.display_name,
                    description=role_def.description,
                    is_system=role_def.is_system,
                    permissions=role_def.permissions or [],
                    users_count=role_counts.get(role_def.name, 0),
                    created_at=role_def.created_at,
                    updated_at=role_def.updated_at,
                )
            )
        return reads

    def list_available_permissions(self) -> list[PermissionDescriptor]:
        """Return the catalog of all configurable platform action descriptors."""
        return ALL_ACTIONS_DESCRIPTORS

    async def get_role_by_id(self, role_id: uuid.UUID) -> RoleDefinition:
        """Fetch role by primary key UUID."""
        await self.ensure_default_roles()
        role_record = await self.session.get(RoleDefinition, role_id)
        if not role_record:
            raise EntityNotFoundError(f"Role with ID '{role_id}' does not exist.")
        return role_record

    async def get_role_by_name(self, name: str) -> RoleDefinition | None:
        """Fetch role definition by name (case-insensitive)."""
        await self.ensure_default_roles()
        stmt = select(RoleDefinition).where(RoleDefinition.name == name.strip().upper())
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def create_role(
        self,
        data: RoleCreate,
        admin_user: User,
    ) -> RoleDefinition:
        """Create a new custom platform role with specified permissions."""
        role_name = data.name.strip().upper()
        existing = await self.get_role_by_name(role_name)
        if existing:
            raise ConflictException(f"Role '{role_name}' already exists.")

        # Sanitize permissions
        valid_actions = {a.value for a in Action}
        sanitized_perms = [p for p in data.permissions if p in valid_actions]

        now_utc = datetime.now(UTC)
        new_role = RoleDefinition(
            name=role_name,
            display_name=data.display_name.strip(),
            description=data.description.strip(),
            is_system=False,
            permissions=sanitized_perms,
            created_at=now_utc,
            updated_at=now_utc,
        )

        self.session.add(new_role)
        await self.session.commit()
        await self.session.refresh(new_role)

        set_dynamic_role_permissions(new_role.name, new_role.permissions)

        await self.audit_service.record_event(
            action=AuditAction.CREATE,
            resource_type="ROLE",
            resource_id=str(new_role.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "role_name": new_role.name,
                "display_name": new_role.display_name,
                "permissions": new_role.permissions,
            },
        )

        return new_role

    async def update_role(
        self,
        role_id: uuid.UUID,
        data: RoleUpdate,
        admin_user: User,
    ) -> RoleDefinition:
        """Update role metadata or modify active permissions matrix."""
        role_record = await self.get_role_by_id(role_id)
        changes: dict[str, Any] = {}

        if data.display_name is not None and data.display_name.strip() != role_record.display_name:
            role_record.display_name = data.display_name.strip()
            changes["display_name"] = role_record.display_name

        if data.description is not None and data.description.strip() != role_record.description:
            role_record.description = data.description.strip()
            changes["description"] = role_record.description

        if data.permissions is not None:
            # Prevent removing universal permissions from ADMIN role
            if role_record.name == UserRole.ADMIN.value:
                # ADMIN must keep universal permissions
                valid_perms = [a.value for a in Action]
            else:
                valid_actions = {a.value for a in Action}
                valid_perms = [p for p in data.permissions if p in valid_actions]

            changes["previous_permissions"] = role_record.permissions
            role_record.permissions = valid_perms
            changes["new_permissions"] = role_record.permissions

        role_record.updated_at = datetime.now(UTC)
        self.session.add(role_record)
        await self.session.commit()
        await self.session.refresh(role_record)

        set_dynamic_role_permissions(role_record.name, role_record.permissions)

        await self.audit_service.record_event(
            action=AuditAction.PERMISSION_CHANGE,
            resource_type="ROLE",
            resource_id=str(role_record.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "role_name": role_record.name,
                "changes": changes,
            },
        )

        return role_record

    async def delete_role(
        self,
        role_id: uuid.UUID,
        admin_user: User,
    ) -> RoleDefinition:
        """Delete a custom platform role if not system-protected and without assigned users."""
        role_record = await self.get_role_by_id(role_id)

        if role_record.is_system:
            raise ConflictException(f"System role '{role_record.name}' is protected and cannot be deleted.")

        # Check if users currently have this role
        users_stmt = select(func.count(User.id)).where(User.role == role_record.name)
        users_res = await self.session.execute(users_stmt)
        user_count = users_res.scalar_one()
        if user_count > 0:
            raise ConflictException(
                f"Cannot delete role '{role_record.name}' because {user_count} user(s) currently possess this role."
            )

        await self.session.delete(role_record)
        await self.session.commit()

        remove_dynamic_role(role_record.name)

        await self.audit_service.record_event(
            action=AuditAction.DELETE_REQUEST,
            resource_type="ROLE",
            resource_id=str(role_record.id),
            user_id=admin_user.id,
            user_name=admin_user.username,
            details={
                "role_name": role_record.name,
                "display_name": role_record.display_name,
            },
        )

        return role_record
