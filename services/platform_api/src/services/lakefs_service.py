"""Async client wrapper for self-hosted lakeFS server REST API."""

from typing import Any, cast

import httpx

from services.platform_api.src.core.config import get_settings
from services.platform_api.src.core.exceptions import (
    EntityAlreadyExistsError,
    EntityNotFoundError,
    StorageError,
)


class LakeFSService:
    """Async client service communicating with self-hosted lakeFS REST API v1.

    Uses HTTP Basic authentication with credentials loaded from Settings
    (LAKEFS_ENDPOINT_URL, LAKEFS_ACCESS_KEY_ID, LAKEFS_SECRET_ACCESS_KEY).
    """

    def __init__(
        self,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        settings = get_settings()
        self.endpoint_url = (endpoint_url or settings.LAKEFS_ENDPOINT_URL).rstrip("/")
        self.access_key_id = access_key_id or settings.LAKEFS_ACCESS_KEY_ID
        self.secret_access_key = secret_access_key or settings.LAKEFS_SECRET_ACCESS_KEY
        self.api_base = f"{self.endpoint_url}/api/v1"
        self._external_client = http_client

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        files: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
    ) -> httpx.Response:
        """Execute an authenticated HTTP request against lakeFS API."""
        url = f"{self.api_base}{path}"
        auth = httpx.BasicAuth(self.access_key_id, self.secret_access_key)

        if self._external_client is not None:
            return await self._external_client.request(
                method, url, json=json, params=params, files=files, data=data, auth=auth
            )
        async with httpx.AsyncClient(timeout=30.0) as client:
            return await client.request(
                method, url, json=json, params=params, files=files, data=data, auth=auth
            )

    async def get_commit(self, repository: str, commit_id: str) -> dict[str, Any]:
        """Fetch commit details from lakeFS.

        Args:
            repository: lakeFS repository name.
            commit_id: Commit SHA / identifier.

        Returns:
            Commit metadata dictionary containing id, committer, message,
            creation_date, metadata, and parents.

        Raises:
            EntityNotFoundError: If the commit or repository does not exist (404).
            StorageError: On authentication failure, server error, or connection failure.
        """
        try:
            response = await self._request(
                "GET",
                f"/repositories/{repository}/commits/{commit_id}",
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS server communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(dict[str, Any], response.json())
        if response.status_code == 404:
            raise EntityNotFoundError(
                f"lakeFS commit '{commit_id}' not found in repository '{repository}'."
            )
        if response.status_code in (401, 403):
            raise StorageError(
                f"lakeFS authentication failed ({response.status_code}): "
                f"check LAKEFS_ACCESS_KEY_ID and LAKEFS_SECRET_ACCESS_KEY."
            )
        raise StorageError(f"lakeFS request failed ({response.status_code}): {response.text}")

    async def get_branch(self, repository: str, branch: str) -> dict[str, Any]:
        """Fetch branch head metadata from lakeFS.

        Args:
            repository: lakeFS repository name.
            branch: Branch name (e.g. "main").

        Returns:
            Branch metadata dictionary containing commit_id and other info.

        Raises:
            EntityNotFoundError: If the branch or repository does not exist (404).
            StorageError: On authentication failure, server error, or connection failure.
        """
        try:
            response = await self._request(
                "GET",
                f"/repositories/{repository}/branches/{branch}",
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS server communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(dict[str, Any], response.json())
        if response.status_code == 404:
            raise EntityNotFoundError(
                f"lakeFS branch '{branch}' not found in repository '{repository}'."
            )
        if response.status_code in (401, 403):
            raise StorageError(
                f"lakeFS authentication failed ({response.status_code}): "
                f"check LAKEFS_ACCESS_KEY_ID and LAKEFS_SECRET_ACCESS_KEY."
            )
        raise StorageError(f"lakeFS request failed ({response.status_code}): {response.text}")

    async def validate_commit_immutability(self, repository: str, commit_id: str) -> dict[str, Any]:
        """Validate that a lakeFS commit exists and return its metadata.

        A commit in lakeFS is inherently immutable once created. This method
        verifies the commit exists and is retrievable, returning its full
        metadata for storage alongside the DatasetVersion record.

        Args:
            repository: lakeFS repository name.
            commit_id: Commit SHA / identifier.

        Returns:
            Commit metadata dict (id, committer, creation_date, message, metadata).

        Raises:
            EntityNotFoundError: If the commit does not exist.
            StorageError: On communication or auth failure.
        """
        return await self.get_commit(repository, commit_id)

    async def list_repositories(self) -> list[dict[str, Any]]:
        """List all repositories from lakeFS."""
        try:
            response = await self._request("GET", "/repositories")
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(list[dict[str, Any]], response.json().get("results", []))
        raise StorageError(f"lakeFS list repositories failed ({response.status_code}): {response.text}")

    async def create_repository(
        self,
        name: str,
        storage_namespace: str | None = None,
        default_branch: str = "main",
    ) -> dict[str, Any]:
        """Create a repository in lakeFS if it does not already exist."""
        clean_name = name.strip().lower()
        if not storage_namespace:
            storage_namespace = f"s3://datasets/repos/{clean_name}"
        try:
            response = await self._request(
                "POST",
                "/repositories",
                json={
                    "name": clean_name,
                    "storage_namespace": storage_namespace,
                    "default_branch": default_branch,
                },
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code in (200, 201):
            return cast(dict[str, Any], response.json())
        if response.status_code == 409:
            return {"id": clean_name, "status": "already_exists"}
        raise StorageError(f"lakeFS create repository failed ({response.status_code}): {response.text}")

    async def ensure_repository(
        self,
        name: str,
        storage_namespace: str | None = None,
        default_branch: str = "main",
    ) -> dict[str, Any]:
        """Ensure a repository exists in lakeFS, creating it if missing."""
        clean_name = name.strip().lower()
        try:
            repos = await self.list_repositories()
            for r in repos:
                if r.get("id") == clean_name:
                    return r
        except Exception:
            pass
        return await self.create_repository(clean_name, storage_namespace, default_branch)

    async def list_branches(self, repository: str) -> list[dict[str, Any]]:
        """List branches for a lakeFS repository."""
        try:
            response = await self._request("GET", f"/repositories/{repository}/branches")
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(list[dict[str, Any]], response.json().get("results", []))
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS repository '{repository}' not found.")
        raise StorageError(f"lakeFS list branches failed ({response.status_code}): {response.text}")

    async def create_branch(
        self, repository: str, name: str, source: str = "main"
    ) -> dict[str, Any]:
        """Create a zero-copy branch from a source branch."""
        try:
            response = await self._request(
                "POST",
                f"/repositories/{repository}/branches",
                json={"name": name, "source": source},
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code in (200, 201):
            return cast(dict[str, Any], response.json())
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS repository '{repository}' or source '{source}' not found.")
        if response.status_code == 409:
            raise EntityAlreadyExistsError(f"lakeFS branch '{name}' already exists.")
        raise StorageError(f"lakeFS create branch failed ({response.status_code}): {response.text}")


    async def list_objects(
        self, repository: str, ref: str = "main", prefix: str = "", amount: int = 1000
    ) -> list[dict[str, Any]]:
        """List objects and files in a branch/ref of a repository."""
        try:
            params: dict[str, Any] = {"amount": amount}
            if prefix:
                params["prefix"] = prefix
            response = await self._request(
                "GET", f"/repositories/{repository}/refs/{ref}/objects/ls", params=params
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(list[dict[str, Any]], response.json().get("results", []))
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS repository '{repository}' or ref '{ref}' not found.")
        raise StorageError(f"lakeFS list objects failed ({response.status_code}): {response.text}")

    async def upload_object(
        self,
        repository: str,
        branch: str,
        path: str,
        content: bytes,
        content_type: str = "application/octet-stream",
    ) -> dict[str, Any]:
        """Upload an object directly to a branch in lakeFS."""
        try:
            filename = path.split("/")[-1] or "file"
            files = {"content": (filename, content, content_type)}
            params = {"path": path}
            response = await self._request(
                "POST",
                f"/repositories/{repository}/branches/{branch}/objects",
                params=params,
                files=files,
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code in (200, 201):
            return cast(dict[str, Any], response.json())
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS branch '{branch}' or repository '{repository}' not found.")
        raise StorageError(f"lakeFS upload failed ({response.status_code}): {response.text}")

    async def get_diff(self, repository: str, branch: str) -> list[dict[str, Any]]:
        """Get uncommitted changes / diff on a branch."""
        try:
            response = await self._request("GET", f"/repositories/{repository}/branches/{branch}/diff")
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(list[dict[str, Any]], response.json().get("results", []))
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS branch '{branch}' or repository '{repository}' not found.")
        raise StorageError(f"lakeFS diff failed ({response.status_code}): {response.text}")

    async def commit(
        self,
        repository: str,
        branch: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Commit changes on a branch."""
        try:
            payload = {"message": message, "metadata": metadata or {}}
            response = await self._request(
                "POST",
                f"/repositories/{repository}/branches/{branch}/commits",
                json=payload,
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code in (200, 201):
            return cast(dict[str, Any], response.json())
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS branch '{branch}' or repository '{repository}' not found.")
        raise StorageError(f"lakeFS commit failed ({response.status_code}): {response.text}")

    async def list_commits(
        self, repository: str, ref: str = "main", amount: int = 20
    ) -> list[dict[str, Any]]:
        """List commit history on a branch/ref."""
        try:
            response = await self._request(
                "GET",
                f"/repositories/{repository}/refs/{ref}/commits",
                params={"amount": amount},
            )
        except httpx.RequestError as exc:
            raise StorageError(f"lakeFS communication failed: {exc}") from exc

        if response.status_code == 200:
            return cast(list[dict[str, Any]], response.json().get("results", []))
        if response.status_code == 404:
            raise EntityNotFoundError(f"lakeFS ref '{ref}' or repository '{repository}' not found.")
        raise StorageError(f"lakeFS list commits failed ({response.status_code}): {response.text}")

