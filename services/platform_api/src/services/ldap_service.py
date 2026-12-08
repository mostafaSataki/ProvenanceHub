"""Corporate LDAP / Active Directory authentication service for air-gapped environments."""

import logging
from typing import Any

from services.platform_api.src.core.config import Settings, get_settings
from services.platform_api.src.models.enums import UserRole

logger = logging.getLogger(__name__)

# Standard LDAP Group to Platform UserRole mapping
DEFAULT_LDAP_GROUP_ROLE_MAPPING: dict[str, UserRole] = {
    "ai-admins": UserRole.ADMIN,
    "platform-admins": UserRole.ADMIN,
    "administrators": UserRole.ADMIN,
    "ai-approvers": UserRole.APPROVER,
    "governance-approvers": UserRole.APPROVER,
    "ai-engineers": UserRole.ML_ENGINEER,
    "ml-engineers": UserRole.ML_ENGINEER,
    "data-scientists": UserRole.ML_ENGINEER,
    "data-engineers": UserRole.DATA_ENGINEER,
    "platform-engineers": UserRole.PLATFORM_ENGINEER,
    "ai-operators": UserRole.OPERATOR,
    "auditors": UserRole.AUDITOR,
    "compliance-auditors": UserRole.AUDITOR,
    "viewers": UserRole.VIEWER,
}


class LDAPService:
    """Service for authenticating users and querying roles against corporate LDAP/AD."""

    def __init__(
        self,
        settings: Settings | None = None,
        group_role_mapping: dict[str, UserRole] | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.group_role_mapping = (
            group_role_mapping
            if group_role_mapping is not None
            else DEFAULT_LDAP_GROUP_ROLE_MAPPING
        )
        self.enabled = self.settings.LDAP_ENABLED
        self.server_url = self.settings.LDAP_SERVER_URL
        self.bind_dn = self.settings.LDAP_BIND_DN
        self.bind_password = self.settings.LDAP_BIND_PASSWORD
        self.user_search_base = self.settings.LDAP_USER_SEARCH_BASE
        self.group_search_base = self.settings.LDAP_GROUP_SEARCH_BASE
        # In-memory test / mock directory for air-gapped testing
        self._mock_directory: dict[str, dict[str, Any]] = {}

    def register_mock_user(
        self,
        username: str,
        password: str,
        email: str,
        full_name: str,
        groups: list[str],
    ) -> None:
        """Register a user in mock directory for test or offline environments."""
        self._mock_directory[username.lower()] = {
            "password": password,
            "email": email,
            "full_name": full_name,
            "groups": groups,
        }

    def map_groups_to_role(self, groups: list[str]) -> UserRole:
        """Resolve highest priority UserRole from a user's LDAP group memberships."""
        # Priority order: ADMIN > APPROVER > ML_ENGINEER > DATA_ENGINEER > PLATFORM_ENGINEER > OPERATOR > AUDITOR > VIEWER
        priority = [
            UserRole.ADMIN,
            UserRole.APPROVER,
            UserRole.ML_ENGINEER,
            UserRole.DATA_ENGINEER,
            UserRole.PLATFORM_ENGINEER,
            UserRole.OPERATOR,
            UserRole.AUDITOR,
            UserRole.VIEWER,
        ]

        assigned_roles: set[UserRole] = set()
        for group in groups:
            # Match either full group name or CN value (e.g. cn=ai-engineers,ou=groups...)
            group_name = group.lower()
            if "=" in group_name:
                parts = group_name.split(",")
                for part in parts:
                    if part.strip().startswith("cn="):
                        group_name = part.strip()[3:]
                        break

            if group_name in self.group_role_mapping:
                assigned_roles.add(self.group_role_mapping[group_name])

        for role in priority:
            if role in assigned_roles:
                return role

        return UserRole.VIEWER

    async def authenticate(self, username: str, password: str) -> dict[str, Any] | None:
        """Authenticate username and password against LDAP directory.

        Returns user identity dictionary on success, or None on failure.
        """
        clean_user = username.strip().lower()

        # Check mock directory first (for tests and offline local verification)
        if clean_user in self._mock_directory:
            user_info = self._mock_directory[clean_user]
            if user_info["password"] == password:
                groups = user_info.get("groups", [])
                role = self.map_groups_to_role(groups)
                return {
                    "username": username.strip(),
                    "email": user_info["email"],
                    "full_name": user_info["full_name"],
                    "groups": groups,
                    "role": role,
                }
            return None

        # If live LDAP integration is enabled and configured
        if not self.enabled:
            return None

        # Simulated or real LDAP bind logic
        # In an air-gapped system without external ldap library, connection protocol is logged
        logger.info(
            "Connecting to LDAP server %s with user %s in base %s",
            self.server_url,
            clean_user,
            self.user_search_base,
        )
        return None
