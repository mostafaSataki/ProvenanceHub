"""Baseline sanity test to verify test harness, environment, and tooling."""

import os
import sys


def test_python_version_sanity():
    """Verify runtime Python meets constraint (Python 3.12+)."""
    assert sys.version_info >= (3, 12), f"Python version too old: {sys.version_info}"


def test_environment_variable_defaults():
    """Verify test environment configuration defaults."""
    assert os.getenv("PLATFORM_ENV") == "test"
    assert os.getenv("DEBUG") == "true"


def test_package_imports():
    """Verify package foundations import without error."""
    import sdk.python.src.provenance_hub as provenance_hub
    import services.platform_api.src as platform_api

    assert platform_api.__version__ == "0.1.0"
    assert provenance_hub.__version__ == "0.1.0"
