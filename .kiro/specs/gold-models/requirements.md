# Requirements Document

## Introduction

This specification defines the creation of the gold layer in the medallion architecture data pipeline. The gold layer represents business-ready data modeled using dimensional modeling principles (Kimball methodology). It consumes data from the silver layer (`slvr_l2`) and organizes it into fact tables, dimension tables, bridge tables, and denormalized views optimized for analytical queries and reporting.

The gold layer follows the established pattern where Flyway creates table and view schemas, and dbt models populate them with transformed data. The dimensional model provides a normalized star/snowflake schema with physical tables, while views offer denormalized convenience queries for analysts.

## Glossary

- **Gold_Layer**: The final layer in the medallion architecture containing business-ready dimensional models optimized for analytics and reporting
- **Silver_Layer**: The intermediate layer (`slvr_l2`) containing cleaned, deduplicated, and normalized entity data
- **Flyway**: Database migration tool that manages schema creation and versioning for tables and views
- **DBT**: Data build tool that transforms and loads data into tables and views
- **Medallion_Architecture**: Data architecture pattern with bronze (raw), silver (cleaned), and gold (business-ready) layers
- **Dimensional_Model**: A data modeling approach using fact tables and dimension tables (Kimball methodology)
- **Fact_Table**: A table containing measurable, quantitative data with foreign keys to dimensions
- **Dimension_Table**: A table containing descriptive attributes for analysis and filtering
- **Bridge_Table**: A table resolving many-to-many relationships between facts and dimensions
- **Incremental_Materialization**: DBT strategy where tables are updated incrementally rather than fully rebuilt
- **Migration**: A versioned SQL file managed by Flyway that defines schema changes
- **Model**: A DBT transformation defined in SQL that reads from sources and writes to target tables or views
- **View_Prefix**: ALL database views MUST be named with the `vw_` prefix to distinguish them from physical tables

## Requirements

### Requirement 1: Gold Schema Object Creation via Flyway

**User Story:** As a database administrator, I want Flyway migrations to create gold layer tables and views, so that the database structure is version-controlled and reproducible.

#### Acceptance Criteria

1. WHEN a Flyway migration is executed, THE Migration SHALL create tables and views in the `gold` schema with appropriate column definitions, data types, and constraints
2. THE Migration SHALL follow the existing naming convention `V<NN>__<Description>.sql` where `<NN>` is the next sequential integer after the highest existing migration
3. THE Migration SHALL include header comments explaining the purpose and design decisions for each table or view
4. THE Migration SHALL define primary keys using business identifiers rather than surrogate keys
5. THE Migration SHALL include `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` column for audit tracking on all tables
6. THE Migration SHALL avoid PostgreSQL reserved keywords in column names (no bare `name`, `source`, `id`, `type`, `date`)
7. THE Migration SHALL define foreign key constraints where direct relationships exist (e.g., `gold.airport` to `gold.country`), but NOT where relationships are resolved via bridge tables (e.g., `gold.country` to `gold.continent` is via `gold.country_continent`)
8. THE Migration SHALL define appropriate CHECK constraints for data quality on tables (e.g., positive values for quantities, valid coordinate ranges)
9. THE Migration SHALL prefix ALL view names with `vw_` to distinguish them from physical tables

### Requirement 2: Gold Airport Fact Table

**User Story:** As a data analyst, I want a fact table containing airport data with foreign keys to dimensions, so that I can perform dimensional analysis on airport locations.

#### Acceptance Criteria

1. THE Airport_Fact_Table SHALL read from `slvr_l2.airport` to produce one row per airport
2. THE Airport_Fact_Table SHALL include columns: `airport_id` (PK), `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id` (FK), `data_source`, `inserted_at`
3. THE Airport_Fact_Table SHALL define a foreign key constraint on `country_id` referencing `gold.country(country_id)`
4. THE Airport_Fact_Table SHALL use `materialized='incremental'` with `incremental_strategy='merge'` and `unique_key='airport_id'`
5. THE Airport_Fact_Table SHALL preserve `inserted_at` timestamps on updates using COALESCE with existing data
6. THE Airport_Fact_Table SHALL set `config(schema='gold', alias='airport', tags=['gold', 'wikidata'])`
7. WHEN an airport has no country mapping in `slvr_l2.airport`, THE Airport_Fact_Table SHALL set `country_id` to NULL

### Requirement 3: Gold Country Dimension Table

**User Story:** As a data analyst, I want a dimension table containing country attributes, so that I can analyze and filter facts by country characteristics.

#### Acceptance Criteria

1. THE Country_Dimension_Table SHALL read from `slvr_l2.country` to produce one row per country
2. THE Country_Dimension_Table SHALL include columns: `country_id` (PK), `country_name`, `iso2`, `iso3`, `area_km2`, `population`, `data_source`, `inserted_at`
3. THE Country_Dimension_Table SHALL NOT include a foreign key to `gold.continent` (relationship is resolved via `gold.country_continent` bridge table in snowflake schema design)
4. THE Country_Dimension_Table SHALL use `materialized='incremental'` with `incremental_strategy='merge'` and `unique_key='country_id'`
5. THE Country_Dimension_Table SHALL preserve `inserted_at` timestamps on updates using COALESCE with existing data
6. THE Country_Dimension_Table SHALL set `config(schema='gold', alias='country', tags=['gold', 'wikidata'])`

### Requirement 4: Gold Continent Dimension Table

**User Story:** As a data analyst, I want a dimension table containing continent attributes, so that I can analyze and filter facts by continent characteristics.

#### Acceptance Criteria

1. THE Continent_Dimension_Table SHALL read from `slvr_l2.continent` to produce one row per continent
2. THE Continent_Dimension_Table SHALL include columns: `continent_id` (PK), `continent_name`, `area_km2`, `population`, `data_source`, `inserted_at`
3. THE Continent_Dimension_Table SHALL use `materialized='incremental'` with `incremental_strategy='merge'` and `unique_key='continent_id'`
4. THE Continent_Dimension_Table SHALL preserve `inserted_at` timestamps on updates using COALESCE with existing data
5. THE Continent_Dimension_Table SHALL set `config(schema='gold', alias='continent', tags=['gold', 'wikidata'])`

### Requirement 5: Gold Country-Continent Bridge Table

**User Story:** As a data analyst, I want a bridge table resolving country-to-continent many-to-many relationships, so that I can traverse hierarchies in dimensional queries.

#### Acceptance Criteria

1. THE Country_Continent_Bridge_Table SHALL read from `slvr_l2.country_continent` to produce one row per country-continent relationship
2. THE Country_Continent_Bridge_Table SHALL include columns: `country_id` (FK), `continent_id` (FK), `data_source`, `inserted_at`
3. THE Country_Continent_Bridge_Table SHALL define a composite primary key on `(country_id, continent_id)`
4. THE Country_Continent_Bridge_Table SHALL define foreign key constraints on `country_id` referencing `gold.country(country_id)` and `continent_id` referencing `gold.continent(continent_id)`
5. THE Country_Continent_Bridge_Table SHALL use `materialized='incremental'` with `incremental_strategy='append'` and `pre_hook='TRUNCATE TABLE {{ this }}'`
6. THE Country_Continent_Bridge_Table SHALL set `config(schema='gold', alias='country_continent', tags=['gold', 'wikidata'])`

### Requirement 6: Gold Airport Geography Denormalized View

**User Story:** As a data analyst, I want a denormalized view joining airport facts with country and continent dimensions, so that I can query the full geographic hierarchy without writing complex joins.

#### Acceptance Criteria

1. THE Airport_Geography_View SHALL join `gold.airport`, `gold.country`, `gold.country_continent`, and `gold.continent` to produce one row per airport with full geographic hierarchy
2. THE Airport_Geography_View SHALL include columns: `airport_id`, `airport_name`, `iata_code`, `longitude`, `latitude`, `country_id`, `country_name`, `iso2`, `iso3`, `continent_id`, `continent_name`
3. THE Airport_Geography_View SHALL use `materialized='view'` to create a SQL view rather than a physical table
4. THE Airport_Geography_View SHALL set `config(schema='gold', alias='vw_airport_geography', tags=['gold', 'wikidata'])`
5. WHEN an airport has no country mapping, THE Airport_Geography_View SHALL exclude that airport from results
6. WHEN a country has multiple continent associations in `gold.country_continent`, THE Airport_Geography_View SHALL return one row per airport-continent combination
7. WHEN a country has no continent mapping, THE Airport_Geography_View SHALL exclude that airport from results

### Requirement 7: DBT Model Documentation and Testing

**User Story:** As a data engineer, I want comprehensive documentation and tests for gold models, so that the models are maintainable and their behavior is verified.

#### Acceptance Criteria

1. THE Gold_Models SHALL be documented in a `_gold__models.yml` file with schema-level and column-level descriptions
2. WHEN a gold model is created, THE Gold_Models_Documentation SHALL include descriptions for the model and each column
3. THE Gold_Models_Documentation SHALL include `data_tests:` for each model testing uniqueness, not-null constraints, and referential integrity
4. THE Gold_Models_Documentation SHALL include `unit_tests:` with at least one test fixture per table model covering edge cases (null values, joins)
5. THE Gold_Model_Unit_Tests SHALL use `expect: rows:` with `_` thousands separators for large integer literals and quoted string scalars
6. WHEN DBT unit tests are executed, THE Unit_Tests SHALL pass for all gold table models
7. THE Gold_Models_Documentation SHALL document view models with descriptions and lineage tracking, confirming that dbt supports full lineage graphs for views

### Requirement 8: Version Control and Changelog Updates

**User Story:** As a repository maintainer, I want version and changelog updates for gold layer additions, so that releases are properly tracked and documented.

#### Acceptance Criteria

1. WHEN gold layer changes are committed, THE Repository_Version SHALL be incremented in the `VERSION` file following semantic versioning
2. THE Changelog SHALL be updated in `CHANGELOG.md` with a new section under the incremented version number
3. THE Changelog_Entry SHALL describe the dimensional model structure (fact tables, dimension tables, bridge tables, views), following the existing "Keep a Changelog" format
4. THE Changelog_Entry SHALL include sections for "Added" features under the new version heading
5. WHEN the pull request is opened, THE PR_Checklist SHALL confirm that VERSION was incremented and CHANGELOG was updated

### Requirement 9: AGENTS.md Documentation Updates

**User Story:** As a developer, I want view naming conventions documented in AGENTS.md files, so that future contributors understand and follow the `vw_` prefix pattern.

#### Acceptance Criteria

1. THE Flyway_AGENTS_Documentation SHALL be updated to include the `vw_` prefix convention for database views created via migrations
2. THE DBT_AGENTS_Documentation SHALL be updated to include the `vw_` prefix convention for view alias configuration in dbt models
3. THE Documentation_Updates SHALL specify that ALL database views MUST use the `vw_` prefix to distinguish them from physical tables
4. THE Documentation_Updates SHALL include examples showing the `vw_` prefix pattern (e.g., `CREATE VIEW gold.vw_airport_geography` in Flyway, `config(alias='vw_airport_geography')` in dbt)
5. WHEN AGENTS.md files are updated, THE Updates SHALL be committed as part of the gold layer implementation pull request

### Requirement 10: Local Testing and Validation

**User Story:** As a developer, I want to validate gold layer changes locally, so that I can verify correctness before committing.

#### Acceptance Criteria

1. WHEN `docker compose up --build` is executed, THE Flyway_Init_Service SHALL apply all new gold table and view migrations successfully
2. WHEN `docker compose up --build dbt` is executed, THE DBT_Service SHALL build all gold models (tables and views) without errors
3. THE DBT_Build_Command SHALL execute data tests and unit tests for gold models
4. WHEN `uv run dbt build --select tag:gold` is executed from the `dbt/` directory, THE Command SHALL build only gold-tagged models
5. WHEN gold models are built, THE Table_Models SHALL contain data transformed from silver layer tables
6. WHEN gold view models are built, THE View_Models SHALL create SQL views with denormalized query results
7. THE Developer SHALL verify gold table and view schemas match Flyway DDL by inspecting the postgres service with psql or equivalent
8. WHEN `uv run dbt test --select tag:gold` is executed, THE Tests SHALL pass for all gold table models
