from unittest.mock import patch

import pytest
from sqlalchemy import text

from services.platform_api.src.core import db
from services.platform_api.src.core.config import Settings


@pytest.mark.asyncio
async def test_db_engine_and_session():
    """Verify get_engine, get_sessionmaker and get_db_session generator."""
    test_settings = Settings(DATABASE_URL="sqlite+aiosqlite:///:memory:")

    with patch("services.platform_api.src.core.db.get_settings", return_value=test_settings):
        # Reset cached engine/sessionmaker
        db._engine = None
        db._sessionmaker = None

        engine = db.get_engine()
        assert engine is not None

        sessionmaker = db.get_sessionmaker()
        assert sessionmaker is not None

        # Test session generator
        async for session in db.get_db_session():
            result = await session.execute(text("SELECT 1"))
            assert result.scalar() == 1
            break

        # Cleanup
        await engine.dispose()
        db._engine = None
        db._sessionmaker = None
