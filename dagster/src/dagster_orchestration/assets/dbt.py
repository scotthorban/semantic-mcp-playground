"""Dagster assets for dbt transformations.

This module uses dagster-dbt integration to automatically discover dbt models
from the dbt project and create Dagster assets with correct dependencies.

The dbt models transform bronze layer data through silver (slvr_l1, slvr_l2)
to gold layer, respecting dbt's ref() and source() dependencies.
"""

from pathlib import Path

from dagster import AssetExecutionContext
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

from dagster_orchestration.config import DbtSettings

# Load dbt settings from environment
dbt_settings = DbtSettings()

# Load dbt project from mounted volume
# The dbt project directory is mounted as read-only in docker-compose
# Only create DbtProject if directory exists (for testing compatibility)
dbt_project_dir = Path(dbt_settings.project_dir)

if dbt_project_dir.exists():
    dbt_project = DbtProject(
        project_dir=dbt_project_dir,
        target=dbt_settings.target,
    )

    # Parse dbt manifest to discover models
    # This generates the manifest.json file that Dagster uses to create assets
    dbt_project.prepare_if_dev()

    @dbt_assets(
        manifest=dbt_project.manifest_path,
        name="dbt_models",
        group_name="dbt",
    )
    def dbt_project_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        """Execute dbt models, respecting dependency graph and incremental strategies.

        This asset represents all dbt models discovered from the dbt project manifest.
        Dagster automatically:
        - Discovers model dependencies via ref() and source()
        - Creates one Dagster asset per dbt model
        - Respects incremental materialization strategies
        - Preserves dbt's merge-based updates for slvr_l2 entities

        The asset executes `dbt build`, which runs models in dependency order and
        supports both TRUNCATE-based (slvr_l1) and merge-based (slvr_l2) incremental
        strategies without modification.

        Args:
            context: Dagster asset execution context for logging
            dbt: DbtCliResource configured with project and profiles directories

        Yields:
            Dagster events from dbt execution (asset materializations, logs, etc.)
        """
        yield from dbt.cli(args=["build"], context=context).stream()
else:
    # In test environments where /dbt doesn't exist, define a placeholder
    # This allows imports to succeed without actual dbt project
    dbt_project_assets = None
