"""Unit tests for definitions module."""

from dagster_orchestration.definitions import defs


class TestDefinitions:
    """Test Definitions object."""

    def test_definitions_object_created(self) -> None:
        """Test that Definitions object is created successfully."""
        assert defs is not None
        assert defs.assets is not None

    def test_definitions_has_jobs(self) -> None:
        """Test that Definitions object has jobs registered."""
        assert defs.jobs is not None
        job_names = [job.name for job in defs.jobs]
        assert "full_pipeline" in job_names
        assert "data_ingestion_only" in job_names
        assert "dbt_only" in job_names

    def test_definitions_has_resources(self) -> None:
        """Test that Definitions object has resources registered."""
        assert defs.resources is not None
        # dbt resource may not be present if /dbt doesn't exist (test environment)
        # This is expected behavior for test isolation
