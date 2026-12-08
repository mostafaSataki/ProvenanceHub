"""Global test configuration and fixtures."""

import os

# Ensure development environment during tests
os.environ.setdefault("PLATFORM_ENV", "test")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("S3_ENDPOINT_URL", "http://localhost:9000")
os.environ.setdefault("S3_ACCESS_KEY_ID", "platform_test_key")
os.environ.setdefault("S3_SECRET_ACCESS_KEY", "platform_test_secret")
