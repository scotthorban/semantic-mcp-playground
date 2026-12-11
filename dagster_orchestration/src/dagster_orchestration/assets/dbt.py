"""Dagster assets for dbt transformations.

This module uses dagster-dbt integration to automatically discover dbt models
from the dbt project and create Dagster assets with correct dependencies.

The dbt models transform bronze layer data through silver (slvr_l1, slvr_l2)
to gold layer, respecting dbt's ref() and source() dependencies.
"""

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from dagster import AssetExecutionContext, AssetKey
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, dbt_assets

from dagster_orchestration.config import DbtSettings


class FlatKeyDbtTranslator(DagsterDbtTranslator):
    """Custom translator that flattens multi-part asset keys into single-part keys.

    This makes asset keys display consistently in the Dagster UI:
    - brnz sources: ['brnz', 'airport_raw'] -> ['brnz_airport_raw']
    - slvr_l2 models: ['slvr_l2', 'slvr_l2_airport'] -> ['slvr_l2_airport'] (removes duplicate prefix)
    - gold models: ['gold', 'gold_airport'] -> ['gold_airport'] (removes duplicate prefix)

    Also assigns assets to groups based on their medallion layer for visual organization.
    """

    def get_asset_key(self, dbt_resource_props: Mapping[str, Any]) -> AssetKey:
        """Generate a flattened asset key from dbt resource properties.

        Args:
            dbt_resource_props: dbt resource properties dictionary

        Returns:
            Flattened AssetKey
        """
        # Get the default key from the parent class
        default_key = super().get_asset_key(dbt_resource_props)

        # If it's a single-part key, return as-is
        if len(default_key.path) == 1:
            return default_key

        # For multi-part keys, join them with underscore
        # e.g., ['brnz', 'airport_raw'] -> 'brnz_airport_raw'
        flattened = "_".join(default_key.path)

        # Remove duplicate prefixes: 'slvr_l2_slvr_l2_continent' -> 'slvr_l2_continent'
        # Check if the flattened key starts with a doubled prefix
        parts = default_key.path
        expected_parts = 2
        if len(parts) == expected_parts and parts[1].startswith(f"{parts[0]}_"):
            # The second part already contains the first part as a prefix
            # Use only the second part
            return AssetKey([parts[1]])

        return AssetKey([flattened])

    def get_group_name(self, dbt_resource_props: Mapping[str, Any]) -> str | None:
        """Assign assets to groups based on their medallion layer.

        Args:
            dbt_resource_props: dbt resource properties dictionary

        Returns:
            Group name string or None
        """
        # Get the asset key to determine the layer
        asset_key = self.get_asset_key(dbt_resource_props)
        key_str = str(asset_key.path[0])

        # Assign to group based on prefix
        if key_str.startswith("brnz_"):
            return "bronze"
        if key_str.startswith("slvr_l1_"):
            return "silver_l1"
        if key_str.startswith("slvr_l2_"):
            return "silver_l2"
        if key_str.startswith("gold_"):
            return "gold"

        # Default to the layer from the original key if present
        return super().get_group_name(dbt_resource_props)


# Load dbt settings from environment
dbt_settings = DbtSettings()

# Load dbt project from mounted volume
# The dbt project directory is mounted as read-only in docker-compose
# Only create dbt assets if directory exists (for testing compatibility)
dbt_project_dir = Path(dbt_settings.project_dir)
manifest_path = dbt_project_dir / "target" / "manifest.json"

if dbt_project_dir.exists() and manifest_path.exists():

    @dbt_assets(
        manifest=manifest_path,
        name="dbt_models",
        dagster_dbt_translator=FlatKeyDbtTranslator(),
    )
    def dbt_project_assets(context: AssetExecutionContext, dbt: DbtCliResource) -> Iterator:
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
        # Use a writable directory for dbt artifacts since /dbt is mounted read-only
        yield from dbt.cli(
            args=["build"],
            context=context,
            target_path=Path("/tmp/dbt_target"),  # noqa: S108
        ).stream()
else:
    # In test environments where /dbt doesn't exist or manifest not generated,
    # define a placeholder. This allows imports to succeed without actual dbt project.
    # The manifest must be pre-generated (e.g., by running `dbt parse` in the dbt directory).
    dbt_project_assets = None
