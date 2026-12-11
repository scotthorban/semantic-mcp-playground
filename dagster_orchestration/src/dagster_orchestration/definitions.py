"""Dagster Definitions object wiring together assets, jobs, and resources.

This module is the entry point for Dagster. It loads all assets from the
assets module, configures resources for database connections and dbt execution,
and registers jobs for pipeline orchestration.
"""

from pathlib import Path

from dagster import Definitions, load_assets_from_modules
from dagster_dbt import DbtCliResource

from dagster_orchestration import assets
from dagster_orchestration.config import DataIngestionSettings, DbtSettings
from dagster_orchestration.jobs import data_ingestion_only, dbt_only, full_pipeline

# Load settings from environment
data_ingestion_settings = DataIngestionSettings()
dbt_settings = DbtSettings()

# Configure dbt resource with project and profiles directories
# Only create if directories exist (for testing compatibility)
dbt_project_dir = Path(dbt_settings.project_dir)
if dbt_project_dir.exists():
    # DbtCliResource configured to work with read-only dbt project mount.
    # The target_path is set in the asset's cli() call, not here.
    dbt_resource = DbtCliResource(
        project_dir=dbt_project_dir,
        profiles_dir=Path(dbt_settings.profiles_dir),
        target=dbt_settings.target,
    )
    resources = {"dbt": dbt_resource}
else:
    # In test environments where /dbt doesn't exist, use empty resources
    resources = {}

# Load all assets from assets module
# This includes data_ingestion assets and dbt_project_assets
all_assets = load_assets_from_modules(modules=[assets])

# Create Definitions object
# This is what Dagster discovers via workspace.yaml
defs = Definitions(
    assets=all_assets,
    jobs=[full_pipeline, data_ingestion_only, dbt_only],
    resources=resources,
)
