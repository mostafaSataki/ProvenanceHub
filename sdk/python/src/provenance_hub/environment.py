"""Hardware, git provenance, and runtime environment auto-detection utilities."""

import hashlib
import importlib.util
import os
import platform
import re
from pathlib import Path
from typing import Any

from provenance_hub.exceptions import ArtifactError


def detect_git_info(search_path: str | Path | None = None) -> tuple[str, str, str | None]:
    """Auto-detect Git repository URL, commit SHA (HEAD), and branch name.

    Inspects local .git directory directly, falling back to environment variables
    or safe default placeholders if not in a git repository.
    """
    repo_url = os.getenv("GIT_REPO_URL", "")
    commit_hash = os.getenv("GIT_COMMIT_HASH", os.getenv("GIT_COMMIT", ""))
    branch = os.getenv("GIT_BRANCH")

    # Attempt to locate .git directory
    start_dir = Path(search_path or os.getcwd()).resolve()
    git_dir: Path | None = None
    curr = start_dir
    while curr != curr.parent:
        candidate = curr / ".git"
        if candidate.exists():
            if candidate.is_dir():
                git_dir = candidate
            elif candidate.is_file():
                # Handle git submodule / worktree .git pointer
                try:
                    content = candidate.read_text().strip()
                    if content.startswith("gitdir:"):
                        ptr = content.split(":", 1)[1].strip()
                        git_dir = (curr / ptr).resolve()
                except Exception:
                    pass
            break
        curr = curr.parent

    if git_dir and git_dir.is_dir():
        # Read HEAD
        head_file = git_dir / "HEAD"
        if head_file.is_file():
            try:
                head_content = head_file.read_text().strip()
                if head_content.startswith("ref:"):
                    ref_path_rel = head_content.split(":", 1)[1].strip()
                    if not branch:
                        branch = ref_path_rel.replace("refs/heads/", "")
                    ref_file = git_dir / ref_path_rel
                    if ref_file.is_file():
                        commit_hash = ref_file.read_text().strip()
                    else:
                        # Check packed-refs
                        packed_refs = git_dir / "packed-refs"
                        if packed_refs.is_file():
                            for line in packed_refs.read_text().splitlines():
                                line = line.strip()
                                if line and not line.startswith("#") and ref_path_rel in line:
                                    parts = line.split()
                                    if len(parts) >= 2:
                                        commit_hash = parts[0]
                                        break
                elif re.match(r"^[0-9a-fA-F]{40}$", head_content):
                    commit_hash = head_content
            except Exception:
                pass

        # Read remote origin from config
        config_file = git_dir / "config"
        if config_file.is_file() and not repo_url:
            try:
                text = config_file.read_text()
                match = re.search(r'\[remote\s+"origin"\][^\[]*url\s*=\s*([^\s\n]+)', text)
                if match:
                    repo_url = match.group(1).strip()
            except Exception:
                pass

    # Defaults / fallback
    if not repo_url:
        repo_url = os.getenv("PROVENANCE_HUB_GIT_REPO", "https://git.internal/ml/unknown-repo.git")
    if not commit_hash or len(commit_hash) != 40:
        commit_hash = os.getenv(
            "PROVENANCE_HUB_GIT_COMMIT", "0000000000000000000000000000000000000000"
        )
    if not branch:
        branch = "main"

    return repo_url, commit_hash, branch


def detect_hardware() -> dict[str, Any]:
    """Detect available compute resources (CPU, GPU, accelerator metadata)."""
    hardware: dict[str, Any] = {
        "cpu_count": os.cpu_count() or 1,
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "cuda_available": False,
        "gpu_count": 0,
        "gpu_devices": [],
    }

    # Check PyTorch CUDA if torch is installed
    if importlib.util.find_spec("torch") is not None:
        try:
            import torch  # type: ignore

            if torch.cuda.is_available():
                gpu_count = torch.cuda.device_count()
                hardware["cuda_available"] = True
                hardware["gpu_count"] = gpu_count
                hardware["gpu_devices"] = [torch.cuda.get_device_name(i) for i in range(gpu_count)]
                hardware["cuda_version"] = torch.version.cuda
        except Exception:
            pass

    return hardware


def detect_environment() -> dict[str, Any]:
    """Capture runtime software environment metadata."""
    packages_to_check = [
        "torch",
        "transformers",
        "accelerate",
        "deepspeed",
        "vllm",
        "mlflow",
        "numpy",
        "scipy",
        "datasets",
    ]

    installed_packages: dict[str, str] = {}
    for pkg in packages_to_check:
        try:
            mod = __import__(pkg)
            installed_packages[pkg] = getattr(mod, "__version__", "unknown")
        except ImportError:
            pass

    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "system": platform.system(),
        "installed_packages": installed_packages,
    }


def calculate_file_sha256(path: str | Path, chunk_size: int = 65536) -> tuple[str, int]:
    """Calculate SHA-256 checksum and size of a file in streaming chunks."""
    file_path = Path(path)
    if not file_path.is_file():
        raise ArtifactError(f"Artifact path does not exist or is not a file: {file_path}")

    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        with file_path.open("rb") as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
                total_bytes += len(chunk)
    except OSError as err:
        raise ArtifactError(f"Failed to read artifact file {file_path}: {err}") from err

    return hasher.hexdigest(), total_bytes
