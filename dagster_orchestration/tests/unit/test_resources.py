"""Unit tests for resources module."""

from dagster_orchestration.resources import DatabaseResource


class TestDatabaseResource:
    """Test DatabaseResource class."""

    def test_create_engine(self) -> None:
        """Test that create_engine creates an engine with correct configuration."""
        resource = DatabaseResource(
            host="postgres",
            port=5432,
            user="test_user",
            password="test_password",
            database="test_db",
        )
        engine = resource.create_engine()

        # Verify engine was created
        assert engine is not None

        # Verify connection URL (password is masked in string representation)
        url_str = str(engine.url)
        assert "postgresql://test_user:" in url_str
        assert "@postgres:5432/test_db" in url_str

        # Verify pool configuration
        assert engine.pool.size() == 5
        assert engine.pool._max_overflow == 10
        assert engine.pool._pre_ping is True
        assert engine.pool._recycle == 3600

    def test_create_engine_with_custom_values(self) -> None:
        """Test create_engine with custom host/port/credentials."""
        resource = DatabaseResource(
            host="localhost",
            port=5433,
            user="custom_user",
            password="custom_password",
            database="custom_db",
        )
        engine = resource.create_engine()

        # Verify connection URL components (password is masked)
        url_str = str(engine.url)
        assert "postgresql://custom_user:" in url_str
        assert "@localhost:5433/custom_db" in url_str
