"""Role-Based Access Control (RBAC) permission matrix and enforcement helpers."""

import enum
from typing import TYPE_CHECKING

from services.platform_api.src.core.exceptions import ForbiddenError
from services.platform_api.src.models.enums import UserRole

if TYPE_CHECKING:
    from services.platform_api.src.models.user import User


class Action(enum.StrEnum):
    """Platform operations subject to role-based access control."""

    CREATE_MODEL = "CREATE_MODEL"
    CREATE_MODEL_VERSION = "CREATE_MODEL_VERSION"
    CREATE_DATASET = "CREATE_DATASET"
    CREATE_DATASET_VERSION = "CREATE_DATASET_VERSION"
    CREATE_RUN = "CREATE_RUN"
    CREATE_EVALUATION = "CREATE_EVALUATION"
    REQUEST_APPROVAL = "REQUEST_APPROVAL"
    DECIDE_APPROVAL = "DECIDE_APPROVAL"
    PROMOTE_MODEL = "PROMOTE_MODEL"
    MANAGE_TEAM = "MANAGE_TEAM"
    CREATE_PROJECT = "CREATE_PROJECT"


# Permitted roles for each platform action
ROLE_PERMISSIONS: dict[Action, set[UserRole]] = {
    Action.CREATE_MODEL: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.CREATE_MODEL_VERSION: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.CREATE_DATASET: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.DATA_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.CREATE_DATASET_VERSION: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.DATA_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.CREATE_RUN: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.CREATE_EVALUATION: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
        UserRole.APPROVER,
    },
    Action.REQUEST_APPROVAL: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
    },
    Action.DECIDE_APPROVAL: {
        UserRole.ADMIN,
        UserRole.APPROVER,
    },
    Action.PROMOTE_MODEL: {
        UserRole.ADMIN,
        UserRole.APPROVER,
        UserRole.OPERATOR,
        UserRole.PLATFORM_ENGINEER,
    },
    Action.MANAGE_TEAM: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
    },
    Action.CREATE_PROJECT: {
        UserRole.ADMIN,
        UserRole.PLATFORM_ENGINEER,
        UserRole.ML_ENGINEER,
        UserRole.DATA_ENGINEER,
    },
}


# In-memory dynamic role permissions cache
DYNAMIC_ROLE_PERMISSIONS: dict[str, set[str]] = {}


def set_dynamic_role_permissions(role_name: str, permissions: list[str]) -> None:
    """Register or update active permissions for a role in the dynamic cache."""
    DYNAMIC_ROLE_PERMISSIONS[role_name.strip().upper()] = set(permissions)


def remove_dynamic_role(role_name: str) -> None:
    """Remove a role from the dynamic permissions cache."""
    DYNAMIC_ROLE_PERMISSIONS.pop(role_name.strip().upper(), None)


def check_role_permission(role: UserRole | str, action: Action) -> bool:
    """Check if a UserRole or custom role string has permission to execute an Action.

    ADMIN role always possesses universal permissions.
    """
    role_str = role.value if isinstance(role, UserRole) else str(role).upper()
    if role_str == UserRole.ADMIN.value:
        return True

    # 1. Check dynamic role permissions cache
    if role_str in DYNAMIC_ROLE_PERMISSIONS:
        return action.value in DYNAMIC_ROLE_PERMISSIONS[role_str]

    # 2. Fallback to default static matrix
    try:
        user_role = UserRole(role_str)
        permitted = ROLE_PERMISSIONS.get(action, set())
        return user_role in permitted
    except ValueError:
        return False


def enforce_role_permission(user: "User", action: Action) -> None:
    """Enforce that user role permits action, raising ForbiddenError if unauthorized."""
    role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
    if not check_role_permission(user.role, action):
        raise ForbiddenError(
            f"User '{user.username}' with role '{role_val}' is not permitted to perform action '{action.value}'."
        )
