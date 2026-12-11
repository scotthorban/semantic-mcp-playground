"""Dagster job definitions for pipeline execution.

This module defines jobs that group assets for different execution scenarios:
- full_pipeline: Execute complete data pipeline (data ingestion + dbt models)
- data_ingestion_only: Execute only data fetchers (continents, countries, airports)
- dbt_only: Execute only dbt models (assumes bronze data already loaded)
"""

from dagster import AssetSelection, define_asset_job

# Job for full pipeline: all data fetchers + all dbt models
full_pipeline = define_asset_job(
    name="full_pipeline",
    description="Execute complete data pipeline: fetch data from Wikidata, then run dbt transformations",
    selection=AssetSelection.all(),
)

# Job for data ingestion only
data_ingestion_only = define_asset_job(
    name="data_ingestion_only",
    description="Execute data fetchers only (continents, countries, airports)",
    selection=AssetSelection.groups("data_ingestion"),
)

# Job for dbt only
dbt_only = define_asset_job(
    name="dbt_only",
    description="Execute dbt models only (assumes bronze data already loaded)",
    selection=AssetSelection.groups("dbt"),
)
