# Implementation Plan: Gold Layer Dimensional Model

## Overview

This implementation creates the gold layer of the medallion architecture, implementing a dimensional model (Kimball methodology) with fact tables, dimension tables, bridge tables, and denormalized views. The gold layer consumes data from `slvr_l2` and organizes it into a star/snowflake schema optimized for analytical queries.

The implementation follows the established pattern where Flyway creates all schema objects (tables and views), and dbt models populate them with transformed data. All changes will be delivered in a single PR, with VERSION and CHANGELOG updated incrementally at the end of each task.

Each task is atomic and combines both Flyway migration and dbt model work for that entity, allowing for incremental review and validation.

## Tasks

- [x] 1. Update AGENTS.md files with view naming conventions
  - **flyway/AGENTS.md**: Add section under "Standards and conventions" documenting `vw_` prefix requirement
    - Specify that ALL database views MUST use `vw_` prefix to distinguish from tables
    - Include example: `CREATE VIEW gold.vw_airport_geography`
    - Explain rationale: visual distinction between physical tables and views
  - **dbt/AGENTS.md**: Add to existing "Layer-prefixed model naming" section documenting `vw_` prefix for view aliases
    - Specify that ALL view models MUST use `config(alias='vw_<entity>')` to match Flyway DDL
    - Include example: `gold_vw_airport_geography.sql` sets `alias='vw_airport_geography'` → `gold.vw_airport_geography`
    - Explain rationale: consistency between dbt model alias and Flyway-created view name
  - **Update VERSION and CHANGELOG**: 
    - Increment VERSION from current value (patch increment for this task)
    - Add/update section in CHANGELOG.md documenting the view naming convention addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 9.1, 9.2, 9.3, 9.4, 9.5_

- [x] 2. Implement gold.continent dimension table
  - **Flyway migration (`flyway/init/V15__Create_gold_continent_table.sql`)**:
    - Define table with columns: `continent_id` (PK), `continent_name`, `area_km2`, `population`, `data_source`, `inserted_at`
    - Add CHECK constraints: `area_km2 >= 0`, `population >= 0`
    - Include header comment explaining dimension table purpose and design decisions
  - **dbt model (`dbt/models/gold/gold_continent.sql`)**:
    - Read from `slvr_l2.continent` via `ref('slvr_l2_continent')`
    - Use incremental merge strategy with `unique_key='continent_id'`
    - Preserve `inserted_at` timestamps on updates using COALESCE pattern
    - Set `config(materialized='incremental', incremental_strategy='merge', unique_key='continent_id', alias='continent', schema='gold', tags=['gold', 'wikidata'])`
    - Select columns: `continent_id`, `continent_name`, `area_km2`, `population`, `data_source`, `inserted_at`
  - **Documentation and tests**: Add to `dbt/models/gold/_gold__models.yml`
    - Document model with schema-level and column-level descriptions
    - Add data tests: uniqueness on `continent_id`, not-null on required columns, range checks on `area_km2` and `population`
  - **Optional unit tests***: Add `unit_tests:` block with fixtures covering typical and edge cases
  - **Update CHANGELOG**: 
    - Add/update section in CHANGELOG.md documenting the gold.continent dimension table addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 4.1, 4.2, 4.3, 4.4, 4.5, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 3. Implement gold.country dimension table
  - **Flyway migration (`flyway/init/V16__Create_gold_country_table.sql`)**:
    - Define table with columns: `country_id` (PK), `country_name`, `iso2`, `iso3`, `area_km2`, `population`, `data_source`, `inserted_at`
    - Add CHECK constraints: `area_km2 >= 0`, `population >= 0`
    - DO NOT add foreign key to gold.continent (relationship via bridge table)
    - Include header comment explaining dimension table and snowflake pattern
  - **dbt model (`dbt/models/gold/gold_country.sql`)**:
    - Read from `slvr_l2.country` via `ref('slvr_l2_country')`
    - Use incremental merge strategy with `unique_key='country_id'`
    - Preserve `inserted_at` timestamps on updates using COALESCE pattern
    - Set `config(materialized='incremental', incremental_strategy='merge', unique_key='country_id', alias='country', schema='gold', tags=['gold', 'wikidata'])`
    - Select columns: `country_id`, `country_name`, `iso2`, `iso3`, `area_km2`, `population`, `data_source`, `inserted_at`
  - **Documentation and tests**: Update `dbt/models/gold/_gold__models.yml`
    - Document model with schema-level and column-level descriptions
    - Add data tests: uniqueness on `country_id`, not-null on required columns, range checks on `area_km2` and `population`
  - **Optional unit tests***: Add `unit_tests:` block with fixtures covering typical and edge cases (NULL optional attributes)
  - **Update CHANGELOG**: 
    - Add/update section in CHANGELOG.md documenting the gold.country dimension table addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.8, 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 4. Implement gold.country_continent bridge table
  - **Flyway migration (`flyway/init/V17__Create_gold_country_continent_table.sql`)**:
    - Define table with columns: `country_id` (FK), `continent_id` (FK), `data_source`, `inserted_at`
    - Add composite primary key on `(country_id, continent_id)`
    - Add foreign key constraints to `gold.country(country_id)` and `gold.continent(continent_id)`
    - Include header comment explaining many-to-many relationship resolution
  - **dbt model (`dbt/models/gold/gold_country_continent.sql`)**:
    - Read from `slvr_l2.country_continent` via `ref('slvr_l2_country_continent')`
    - Use incremental append strategy with `pre_hook='TRUNCATE TABLE {{ this }}'`
    - Set `config(materialized='incremental', incremental_strategy='append', pre_hook='TRUNCATE TABLE {{ this }}', alias='country_continent', schema='gold', tags=['gold', 'wikidata'])`
    - Select columns: `country_id`, `continent_id`, `data_source`, `inserted_at`
    - Use `now() AS inserted_at` (TRUNCATE strategy, not merge)
  - **Documentation and tests**: Update `dbt/models/gold/_gold__models.yml`
    - Document model with schema-level and column-level descriptions
    - Add data tests: composite uniqueness on `(country_id, continent_id)`, not-null on all columns, referential integrity tests for both foreign keys
  - **Optional unit tests***: Add `unit_tests:` block with fixture covering multi-continent country scenario
  - **Update CHANGELOG**: 
    - Add/update section in CHANGELOG.md documenting the gold.country_continent bridge table addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 5. Implement gold.airport fact table
  - **Flyway migration (`flyway/init/V18__Create_gold_airport_table.sql`)**:
    - Define table with columns: `airport_id` (PK), `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id` (FK), `data_source`, `inserted_at`
    - Add CHECK constraints: `-180 <= longitude <= 180`, `-90 <= latitude <= 90`
    - Add foreign key constraint on `country_id` referencing `gold.country(country_id)`
    - Include header comment explaining fact table and geographic constraints
  - **dbt model (`dbt/models/gold/gold_airport.sql`)**:
    - Read from `slvr_l2.airport` via `ref('slvr_l2_airport')`
    - Use incremental merge strategy with `unique_key='airport_id'`
    - Preserve `inserted_at` timestamps on updates using COALESCE pattern
    - Set `config(materialized='incremental', incremental_strategy='merge', unique_key='airport_id', alias='airport', schema='gold', tags=['gold', 'wikidata'])`
    - Select columns: `airport_id`, `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id`, `data_source`, `inserted_at`
    - Handle NULL `country_id` by filtering or setting to NULL as per requirement
  - **Documentation and tests**: Update `dbt/models/gold/_gold__models.yml`
    - Document model with schema-level and column-level descriptions
    - Add data tests: uniqueness on `airport_id`, not-null on required columns (excluding nullable `iata_code`), referential integrity test for `country_id`, range checks on longitude/latitude
  - **Optional unit tests***: Add `unit_tests:` block with fixtures covering typical case, NULL `iata_code`, and coordinate boundary values
  - **Update CHANGELOG**: 
    - Add/update section in CHANGELOG.md documenting the gold.airport fact table addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 6. Implement gold.vw_airport_geography denormalized view
  - **Flyway migration (`flyway/init/V19__Create_gold_vw_airport_geography_view.sql`)**:
    - Define view joining `gold.airport`, `gold.country`, `gold.country_continent`, `gold.continent`
    - Use INNER JOINs for denormalized hierarchy
    - Include columns: `airport_id`, `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id`, `country_name`, `iso2`, `iso3`, `continent_id`, `continent_name`
    - Use `vw_` prefix for view name as per naming convention
    - Include header comment explaining denormalized view purpose and join logic
  - **dbt model (`dbt/models/gold/gold_vw_airport_geography.sql`)**:
    - Join `ref('gold_airport')`, `ref('gold_country')`, `ref('gold_country_continent')`, `ref('gold_continent')` using INNER JOINs
    - Use `materialized='view'` (not table)
    - Set `config(materialized='view', alias='vw_airport_geography', schema='gold', tags=['gold', 'wikidata'])`
    - Select columns: `airport_id`, `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id`, `country_name`, `iso2`, `iso3`, `continent_id`, `continent_name`
  - **Documentation**: Update `dbt/models/gold/_gold__models.yml`
    - Document view model with schema-level and column-level descriptions
    - Include lineage tracking via `ref()` calls in documentation
    - Note that one row per `(airport_id, continent_id)` combination is expected behavior for multi-continent countries
  - **Update CHANGELOG**: 
    - Add/update section in CHANGELOG.md documenting the gold.vw_airport_geography denormalized view addition
    - Follow "Keep a Changelog" format with clear, concise descriptions
  - _Requirements: 1.1, 1.2, 1.3, 1.9, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 6.7, 7.1, 7.2, 7.7, 8.1, 8.2, 8.3, 8.4, 8.5_

- [ ] 7. Final validation and PR preparation
  - Run full stack from repository root: `docker compose down -v --remove-orphans && docker compose up --build`
  - Verify entire pipeline completes successfully: postgres → flyway-init → data-ingestion → dbt
  - Check dbt logs for gold layer build: `docker compose logs dbt | grep -i "gold"`
  - Inspect gold schema in postgres: `docker exec -it <postgres_container> psql -U postgres -d postgres -c "\dt gold.*; \dv gold.*"`
  - From `dbt/` directory, run `uv run dbt test --select tag:gold` and verify all data tests pass
  - Query `gold.vw_airport_geography` and verify denormalized results with full hierarchy
  - Verify VERSION was incremented and CHANGELOG has new section matching VERSION
  - Confirm all AGENTS.md updates are committed
  - Ensure all tests pass, ask the user if questions arise.
  - _Requirements: 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8_

## Notes

- Each task (2-6) is atomic and combines Flyway migration + dbt model + documentation/tests + VERSION/CHANGELOG updates for that entity
- The CHANGELOG is updated at the end of each task (not upfront) to document incremental progress
- Tasks marked with `*` are optional and can be skipped for faster MVP (applies to unit test sub-bullets only)
- Each task references specific requirements for traceability
- AGENTS.md updates are completed FIRST (task 1) to establish conventions before implementation
- The implementation follows the established pattern: Flyway creates schema objects, dbt populates them
- All changes are delivered in a single PR with multiple patch version increments (one per task)
- The bridge table uses TRUNCATE strategy (not merge) due to mapping dependency
- Property-based testing does NOT apply to this IaC feature (see design Testing Strategy section)
- User will review each task individually, so intermediate checkpoints have been removed

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2", "3"] },
    { "id": 2, "tasks": ["4", "5"] },
    { "id": 3, "tasks": ["6"] },
    { "id": 4, "tasks": ["7"] }
  ]
}
```
