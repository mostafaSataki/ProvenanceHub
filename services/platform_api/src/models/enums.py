"""Database and domain enumeration types."""

import enum


class UserRole(enum.StrEnum):
    """User authorization roles."""

    ADMIN = "ADMIN"
    PLATFORM_ENGINEER = "PLATFORM_ENGINEER"
    ML_ENGINEER = "ML_ENGINEER"
    DATA_ENGINEER = "DATA_ENGINEER"
    APPROVER = "APPROVER"
    OPERATOR = "OPERATOR"
    AUDITOR = "AUDITOR"
    VIEWER = "VIEWER"


class ProjectPermission(enum.StrEnum):
    """Permissions for multi-team project collaboration."""

    VIEWER = "viewer"
    CONTRIBUTOR = "contributor"
    ADMIN = "admin"


class ModelLifecycleState(enum.StrEnum):
    """Model version lifecycle states."""

    DRAFT = "DRAFT"
    TRAINED = "TRAINED"
    EVALUATED = "EVALUATED"
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    RELEASED = "RELEASED"
    DEPLOYED = "DEPLOYED"
    DEPRECATED = "DEPRECATED"
    ARCHIVED = "ARCHIVED"
    FAILED = "FAILED"


class DatasetLifecycleState(enum.StrEnum):
    """Dataset version lifecycle states."""

    REGISTERED = "REGISTERED"
    VERSIONED = "VERSIONED"
    VALIDATED = "VALIDATED"
    APPROVED = "APPROVED"
    AVAILABLE = "AVAILABLE"
    DEPRECATED = "DEPRECATED"
    ARCHIVED = "ARCHIVED"


class RunStatus(enum.StrEnum):
    """Training run execution statuses."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    KILLED = "KILLED"


class EvaluationStatus(enum.StrEnum):
    """Model evaluation result statuses."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    PASSED = "PASSED"
    FAILED = "FAILED"
    ERROR = "ERROR"


class ApprovalDecision(enum.StrEnum):
    """Model approval decisions."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class AuditAction(enum.StrEnum):
    """Audit event action categories."""

    LOGIN = "LOGIN"
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    DELETE_REQUEST = "DELETE_REQUEST"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    PROMOTE = "PROMOTE"
    PUBLISH = "PUBLISH"
    DEPLOY = "DEPLOY"
    PERMISSION_CHANGE = "PERMISSION_CHANGE"
    PROFILE_UPDATED = "PROFILE_UPDATED"
    AVATAR_UPDATED = "AVATAR_UPDATED"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"
    SESSION_REVOKED = "SESSION_REVOKED"
    ALL_SESSIONS_REVOKED = "ALL_SESSIONS_REVOKED"
    API_TOKEN_CREATED = "API_TOKEN_CREATED"
    API_TOKEN_REVOKED = "API_TOKEN_REVOKED"
    ALL_API_TOKENS_REVOKED = "ALL_API_TOKENS_REVOKED"
    MFA_ENABLED = "MFA_ENABLED"
    MFA_DISABLED = "MFA_DISABLED"
    NOTIFICATION_PREFERENCE_CHANGED = "NOTIFICATION_PREFERENCE_CHANGED"


# Valid state transitions for model versions
VALID_MODEL_TRANSITIONS: dict[ModelLifecycleState, set[ModelLifecycleState]] = {
    ModelLifecycleState.DRAFT: {ModelLifecycleState.TRAINED, ModelLifecycleState.FAILED},
    ModelLifecycleState.TRAINED: {ModelLifecycleState.EVALUATED, ModelLifecycleState.FAILED},
    ModelLifecycleState.EVALUATED: {
        ModelLifecycleState.PENDING_APPROVAL,
        ModelLifecycleState.FAILED,
    },
    ModelLifecycleState.PENDING_APPROVAL: {
        ModelLifecycleState.APPROVED,
        ModelLifecycleState.REJECTED,
    },
    ModelLifecycleState.APPROVED: {
        ModelLifecycleState.RELEASED,
        ModelLifecycleState.ARCHIVED,
    },
    ModelLifecycleState.REJECTED: {ModelLifecycleState.ARCHIVED},
    ModelLifecycleState.RELEASED: {
        ModelLifecycleState.DEPLOYED,
        ModelLifecycleState.DEPRECATED,
        ModelLifecycleState.ARCHIVED,
    },
    ModelLifecycleState.DEPLOYED: {
        ModelLifecycleState.DEPRECATED,
        ModelLifecycleState.ARCHIVED,
    },
    ModelLifecycleState.DEPRECATED: {ModelLifecycleState.ARCHIVED},
    ModelLifecycleState.ARCHIVED: set(),
    ModelLifecycleState.FAILED: {ModelLifecycleState.ARCHIVED},
}

# Frozen states where model version metadata is strictly immutable
FROZEN_MODEL_STATES: set[ModelLifecycleState] = {
    ModelLifecycleState.APPROVED,
    ModelLifecycleState.RELEASED,
    ModelLifecycleState.DEPLOYED,
    ModelLifecycleState.DEPRECATED,
    ModelLifecycleState.ARCHIVED,
}

# Valid state transitions for dataset versions
VALID_DATASET_TRANSITIONS: dict[DatasetLifecycleState, set[DatasetLifecycleState]] = {
    DatasetLifecycleState.REGISTERED: {DatasetLifecycleState.VERSIONED},
    DatasetLifecycleState.VERSIONED: {DatasetLifecycleState.VALIDATED},
    DatasetLifecycleState.VALIDATED: {
        DatasetLifecycleState.APPROVED,
        DatasetLifecycleState.DEPRECATED,
    },
    DatasetLifecycleState.APPROVED: {
        DatasetLifecycleState.AVAILABLE,
        DatasetLifecycleState.DEPRECATED,
    },
    DatasetLifecycleState.AVAILABLE: {
        DatasetLifecycleState.DEPRECATED,
        DatasetLifecycleState.ARCHIVED,
    },
    DatasetLifecycleState.DEPRECATED: {DatasetLifecycleState.ARCHIVED},
    DatasetLifecycleState.ARCHIVED: set(),
}

# Frozen states where dataset version metadata and files are strictly immutable
FROZEN_DATASET_STATES: set[DatasetLifecycleState] = {
    DatasetLifecycleState.VALIDATED,
    DatasetLifecycleState.APPROVED,
    DatasetLifecycleState.AVAILABLE,
    DatasetLifecycleState.DEPRECATED,
    DatasetLifecycleState.ARCHIVED,
}


class MediaState(enum.StrEnum):
    """Lifecycle states for model card media attachments."""

    UPLOADING = "UPLOADING"
    READY = "READY"
    FAILED = "FAILED"
    DELETE_PENDING = "DELETE_PENDING"
    DELETED = "DELETED"
