# Design Document: Gold Layer Dimensional Model

## Overview

The gold layer represents the final, business-ready layer in the medallion architecture, implementing dimensional modeling principles (Kimball methodology) for analytical queries and reporting. This design defines fact tables, dimension tables, bridge tables, and denormalized views that consume data from the silver layer (`slvr_l2`) and organize it into a star/snowflake schema optimized for OLAP workloads.

The gold layer follows the established architectural pattern where:
1. **Flyway** creates all table and view schemas via versioned SQL migrations
2. **dbt** populates tables and views with transformed data
3. Physical tables store normalized dimensional data
4. Views (prefixed with `vw_`) provide denormalized convenience queries for analysts

The dimensional model centers on airport locations as the primary fact, with country and continent as dimension tables, resolved through a bridge table that handles the many-to-many country-continent relationship. A denormalized view joins the entire geographic hierarchy for simplified analytical queries.

### Design Goals

- Provide business-ready dimensional model for geographic analysis
- Maintain referential integrity through foreign key constraints
- Enable efficient incremental updates via dbt merge strategy
- Support complex geographic hierarchies (countries spanning multiple continents)
- Offer both normalized tables (for data quality) and denormalized views (for analyst convenience)
- Follow existing project conventions for schema ownership, naming, and materialization strategies

### Non-Goals

- This design does not introduce new entities beyond airport, country, and continent
- This design does not implement slowly changing dimensions (SCD Type 2) — entities are updated in-place
- This design does not add aggregated fact tables or rollups — views provide denormalization only
- This design does not add business metrics or calculated measures — the gold layer stores dimensional attributes only

## Architecture

### Layer Responsibilities

**Flyway (`flyway/init/V*.sql`)**
- Creates all `gold.*` tables with primary keys, foreign keys, CHECK constraints, and column types
- Creates all `gold.vw_*` views (DDL only, no data)
- Enforces referential integrity at the database level
- Version-controls all schema changes

**dbt (`dbt/models/gold/*.sql`)**
- Reads from `slvr_l2.*` tables (sources)
- Populates `gold.*` tables with transformed data
- Uses incremental merge strategy for dimensions and fact table (preserves `inserted_at` timestamps)
- Uses TRUNCATE strategy for bridge table (full refresh due to mapping dependency)
- Creates view definitions for denormalized queries
- Maintains lineage documentation and test coverage

### Data Flow

```mermaid
flowchart TD
    %% Silver Layer Sources
    slvr_continent[slvr_l2.continent]
    slvr_country[slvr_l2.country]
    slvr_country_continent[slvr_l2.country_continent]
    slvr_airport[slvr_l2.airport]
    
    %% Gold Layer Dimensions
    gold_continent[gold.continent<br/>dimension]
    gold_country[gold.country<br/>dimension]
    
    %% Gold Layer Bridge
    gold_bridge[gold.country_continent<br/>bridge]
    
    %% Gold Layer Fact
    gold_airport[gold.airport<br/>fact]
    
    %% Gold Layer View
    gold_view[gold.vw_airport_geography<br/>denormalized view]
    
    %% Data Flow: Silver to Gold Dimensions
    slvr_continent --> gold_continent
    slvr_country --> gold_country
    
    %% Data Flow: Silver to Gold Bridge
    slvr_country_continent --> gold_bridge
    gold_continent --> gold_bridge
    gold_country --> gold_bridge
    
    %% Data Flow: Silver to Gold Fact
    slvr_airport --> gold_airport
    
    %% Foreign Key Relationships
    gold_country -.->|FK| gold_airport
    
    %% Data Flow: Gold Tables to View
    gold_airport --> gold_view
    gold_country --> gold_view
    gold_bridge --> gold_view
    gold_continent --> gold_view
    
    %% Styling
    classDef silverLayer fill:#e1f5ff,stroke:#0066cc,stroke-width:2px
    classDef goldDimension fill:#fff4e6,stroke:#ff9800,stroke-width:2px
    classDef goldBridge fill:#f3e5f5,stroke:#9c27b0,stroke-width:2px
    classDef goldFact fill:#e8f5e9,stroke:#4caf50,stroke-width:2px
    classDef goldView fill:#fff9c4,stroke:#fbc02d,stroke-width:2px
    
    class slvr_continent,slvr_country,slvr_country_continent,slvr_airport silverLayer
    class gold_continent,gold_country goldDimension
    class gold_bridge goldBridge
    class gold_airport goldFact
    class gold_view goldView
```

### Dimensional Model Design

**Star/Snowflake Hybrid**
- **Fact Table**: `gold.airport` — measurable location data with foreign keys to dimensions
- **Dimensions**: `gold.country`, `gold.continent` — descriptive attributes for filtering/grouping
- **Bridge Table**: `gold.country_continent` — resolves many-to-many relationship (snowflake pattern)
- **Denormalized View**: `gold.vw_airport_geography` — flattens the hierarchy for analyst convenience

**Why Bridge Table Instead of Direct FK**
Countries can legitimately belong to multiple continents (e.g., Russia spans Europe and Asia, Turkey spans Europe and Asia, Egypt spans Africa and Asia). A direct foreign key `gold.country.continent_id` would force a single continent per country, losing this geographic nuance. The bridge table preserves the many-to-many relationship while maintaining referential integrity.

**Why Both Tables and Views**
- **Tables** store normalized data with referential integrity, enabling incremental updates and historical timestamp tracking
- **Views** provide denormalized queries for analysts who need the full hierarchy without writing multi-table joins

## Components and Interfaces

### Component 1: Flyway Migrations

**Purpose**: Define all gold layer schema objects (tables and views) via versioned SQL migrations.

**Migration Sequence**
Following the existing sequential numbering pattern (last migration is `V14`), the gold layer requires:

1. **V15__Create_gold_continent_table.sql** — dimension table for continents
2. **V16__Create_gold_country_table.sql** — dimension table for countries
3. **V17__Create_gold_country_continent_table.sql** — bridge table for country-continent relationships
4. **V18__Create_gold_airport_table.sql** — fact table for airports
5. **V19__Create_gold_vw_airport_geography_view.sql** — denormalized view joining all geographic entities

**Common Schema Patterns**
Every gold table includes:
- Business key as primary key (e.g., `airport_id BIGINT PRIMARY KEY`)
- Descriptive attributes with appropriate data types
- `data_source TEXT NOT NULL` — tracks data provenance
- `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` — audit timestamp
- CHECK constraints for data quality (e.g., coordinate ranges, positive areas)
- Foreign key constraints where direct relationships exist

**View Naming Convention**
All views MUST use the `vw_` prefix (e.g., `gold.vw_airport_geography`) to distinguish them from physical tables. This convention is enforced across both Flyway DDL and dbt model aliases.

### Component 2: dbt Models

**Purpose**: Populate gold tables and views with data transformed from `slvr_l2.*` sources.

**Model Organization**
```
dbt/models/gold/
├── _gold__models.yml        # schema documentation, tests
├── gold_continent.sql        # dimension model
├── gold_country.sql          # dimension model
├── gold_country_continent.sql # bridge model
├── gold_airport.sql          # fact model
└── gold_vw_airport_geography.sql  # denormalized view model
```

**Model Configuration Pattern**
Every gold model uses:
- `config(schema='gold', tags=['gold', 'wikidata'])`
- Layer prefix NOT needed in model names (gold is the final layer, no ambiguity)
- `alias='<entity>'` for tables, `alias='vw_<entity>'` for views

**Materialization Strategies**

| Model Type | Strategy | Rationale |
|------------|----------|-----------|
| Dimension tables (continent, country) | `incremental` + `merge` + `unique_key='<id>'` | Preserves `inserted_at` on updates, efficient for large dimension changes |
| Fact table (airport) | `incremental` + `merge` + `unique_key='airport_id'` | Same as dimensions — airports are facts but treated as slowly changing |
| Bridge table (country_continent) | `incremental` + `append` + `pre_hook='TRUNCATE'` | Full refresh required due to mapping dependency chain |
| Views (vw_airport_geography) | `materialized='view'` | SQL view, not materialized table |

**Timestamp Preservation Logic**
Merge-based models preserve `inserted_at` on updates using the established pattern:
```sql
{% if is_incremental() %}
WITH existing_data AS (
    SELECT entity_id, inserted_at FROM {{ this }}
),
-- ... transformation CTEs ...
SELECT
    source_data.*,
    COALESCE(existing_data.inserted_at, now()) AS inserted_at
FROM source_data
LEFT JOIN existing_data ON source_data.entity_id = existing_data.entity_id
{% else %}
-- ... transformation CTEs ...
SELECT
    source_data.*,
    now() AS inserted_at
FROM source_data
{% endif %}
```

### Component 3: Documentation and Testing

**Documentation Requirements**
- `_gold__models.yml` documents all models with schema-level and column-level descriptions
- Each model references its upstream dependencies (`ref()` calls)
- Lineage tracking maintained for full data flow visibility

**Data Tests**
- Uniqueness: primary keys on all dimension and fact tables
- Not-null: required columns on all tables
- Referential integrity: foreign key relationships between tables
- Accepted values: CHECK constraint validations (coordinate ranges, positive populations)

**Unit Tests**
Each table model includes at least one unit test fixture covering:
- Typical case: standard entity with all attributes populated
- Edge case: NULL optional attributes, boundary values (e.g., airport at coordinate extremes)
- Join case: multi-continent country scenario for bridge table

Unit test `expect:` fixtures follow the established formatting:
- Thousands separators for large integers (e.g., `population: 1_400_000_000`)
- Quoted string scalars (e.g., `country_name: "China"`)
- Realistic data mimicking `slvr_l2` output

## Data Models

### Model 1: gold.continent (Dimension)

**Purpose**: Dimension table containing continent descriptive attributes for geographic analysis.

**Columns**
- `continent_id BIGINT PRIMARY KEY` — Wikidata QID, business key
- `continent_name TEXT NOT NULL` — descriptive name (e.g., "Africa", "Europe")
- `area_km2 NUMERIC` — land area in square kilometers
- `population NUMERIC` — total population (rounded to 4 significant figures)
- `data_source TEXT NOT NULL` — data provenance (e.g., "wikidata")
- `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` — audit timestamp

**Data Quality Constraints**
- CHECK: `area_km2 >= 0` (land area cannot be negative)
- CHECK: `population >= 0` (population cannot be negative)

**Transformation Logic**
- Read from `slvr_l2.continent` (1:1 mapping)
- No additional transformations beyond copying attributes
- Merge strategy preserves `inserted_at` on updates

**dbt Configuration**
```sql
config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='continent_id',
    alias='continent',
    schema='gold',
    tags=['gold', 'wikidata']
)
```

### Model 2: gold.country (Dimension)

**Purpose**: Dimension table containing country descriptive attributes for geographic analysis.

**Columns**
- `country_id BIGINT PRIMARY KEY` — Wikidata QID, business key
- `country_name TEXT NOT NULL` — descriptive name (e.g., "United States", "China")
- `iso2 TEXT` — ISO 3166-1 alpha-2 code (e.g., "US", "CN")
- `iso3 TEXT` — ISO 3166-1 alpha-3 code (e.g., "USA", "CHN")
- `area_km2 NUMERIC` — land area in square kilometers
- `population NUMERIC` — total population (rounded to 4 significant figures)
- `data_source TEXT NOT NULL` — data provenance (e.g., "wikidata")
- `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` — audit timestamp

**Data Quality Constraints**
- CHECK: `area_km2 >= 0`
- CHECK: `population >= 0`
- No foreign key to `gold.continent` (relationship resolved via bridge table)

**Transformation Logic**
- Read from `slvr_l2.country` (1:1 mapping)
- No additional transformations beyond copying attributes
- Merge strategy preserves `inserted_at` on updates

**dbt Configuration**
```sql
config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='country_id',
    alias='country',
    schema='gold',
    tags=['gold', 'wikidata']
)
```

### Model 3: gold.country_continent (Bridge)

**Purpose**: Bridge table resolving many-to-many relationship between countries and continents.

**Columns**
- `country_id BIGINT NOT NULL` — foreign key to `gold.country(country_id)`
- `continent_id BIGINT NOT NULL` — foreign key to `gold.continent(continent_id)`
- `data_source TEXT NOT NULL` — data provenance
- `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` — audit timestamp
- PRIMARY KEY: `(country_id, continent_id)`

**Referential Integrity**
- FOREIGN KEY `country_id` REFERENCES `gold.country(country_id)`
- FOREIGN KEY `continent_id` REFERENCES `gold.continent(continent_id)`

**Transformation Logic**
- Read from `slvr_l2.country_continent` (which already resolved continent mappings)
- 1:1 copy from silver to gold
- TRUNCATE strategy: full refresh on every run (dependency on continent_name_mapping changes)

**Why TRUNCATE Instead of Merge**
The bridge table depends on the continent name mapping reference data. If the mapping changes (e.g., adding a new Wikidata subcategory), all country-continent relationships must be reprocessed. TRUNCATE ensures the bridge table always reflects the latest mapping state.

**dbt Configuration**
```sql
config(
    materialized='incremental',
    incremental_strategy='append',
    pre_hook='TRUNCATE TABLE {{ this }}',
    alias='country_continent',
    schema='gold',
    tags=['gold', 'wikidata']
)
```

### Model 4: gold.airport (Fact)

**Purpose**: Fact table containing airport location data with foreign keys to geographic dimensions.

**Columns**
- `airport_id BIGINT PRIMARY KEY` — Wikidata QID, business key
- `airport_name TEXT NOT NULL` — descriptive name (e.g., "John F. Kennedy International Airport")
- `iata_code TEXT` — IATA 3-letter code (e.g., "JFK"), nullable (not all airports have IATA codes)
- `longitude NUMERIC(9,6)` — longitude in decimal degrees, CHECK constraint: `-180 <= longitude <= 180`
- `latitude NUMERIC(9,6)` — latitude in decimal degrees, CHECK constraint: `-90 <= latitude <= 90`
- `country_id BIGINT NOT NULL` — foreign key to `gold.country(country_id)`
- `data_source TEXT NOT NULL` — data provenance
- `inserted_at TIMESTAMPTZ NOT NULL DEFAULT now()` — audit timestamp

**Referential Integrity**
- FOREIGN KEY `country_id` REFERENCES `gold.country(country_id)`
- No direct foreign key to continent (resolved via `gold.country_continent` bridge)

**Transformation Logic**
- Read from `slvr_l2.airport` (1:1 mapping)
- No additional transformations beyond copying attributes
- Merge strategy preserves `inserted_at` on updates
- NULL `country_id` handling: if `slvr_l2.airport.country_id` is NULL, the airport is excluded (airport must have a country)

**dbt Configuration**
```sql
config(
    materialized='incremental',
    incremental_strategy='merge',
    unique_key='airport_id',
    alias='airport',
    schema='gold',
    tags=['gold', 'wikidata']
)
```

### Model 5: gold.vw_airport_geography (Denormalized View)

**Purpose**: Denormalized view joining airport facts with country and continent dimensions for simplified analytical queries.

**Columns**
- `airport_id` — from `gold.airport`
- `airport_name` — from `gold.airport`
- `iata_code` — from `gold.airport`
- `longitude` — from `gold.airport`
- `latitude` — from `gold.airport`
- `country_id` — from `gold.country`
- `country_name` — from `gold.country`
- `iso2` — from `gold.country`
- `iso3` — from `gold.country`
- `continent_id` — from `gold.continent`
- `continent_name` — from `gold.continent`

**Join Logic**
```sql
gold.airport
INNER JOIN gold.country ON airport.country_id = country.country_id
INNER JOIN gold.country_continent ON country.country_id = country_continent.country_id
INNER JOIN gold.continent ON country_continent.continent_id = continent.continent_id
```

**Row Cardinality**
- One row per `(airport_id, continent_id)` combination
- Airports in countries spanning multiple continents will appear multiple times (e.g., an airport in Turkey appears in both Europe and Asia rows)
- Airports without country mapping are excluded (INNER JOIN)
- Countries without continent mapping exclude their airports (INNER JOIN)

**Use Cases**
- Analysts querying "all airports in Africa" without writing multi-table joins
- Reporting tools that need flattened geographic hierarchies
- Dashboards showing airport distribution by continent/country

**dbt Configuration**
```sql
config(
    materialized='view',
    alias='vw_airport_geography',
    schema='gold',
    tags=['gold', 'wikidata']
)
```

**Materialization Strategy**
SQL view (not materialized table) — provides real-time query results over the underlying tables. No data storage or refresh needed; view definition is recomputed on every query.

## Error Handling

### Schema Migration Errors

**Problem**: Flyway migration fails during `docker compose up`.

**Detection**: `flyway-init` container exits non-zero, logs show SQL syntax error or constraint violation.

**Handling**:
1. Review migration SQL for syntax errors, naming conflicts with existing objects
2. Check that referenced schemas exist (`gold` schema created in `V01`)
3. Verify no duplicate version numbers (Flyway enforces unique sequential versioning)
4. Fix migration file, tear down stack (`docker compose down -v`), rebuild

**Prevention**: Test migrations locally using `docker compose up --build` before committing.

### dbt Build Errors

**Problem**: `dbt build` fails with relation not found, type mismatch, or constraint violation.

**Detection**: dbt logs show SQL compilation or execution errors, often with Postgres error messages.

**Handling**:
1. **Relation not found**: Verify Flyway migration created the target table/view before dbt model runs
2. **Type mismatch**: Check column types in dbt model match Flyway DDL exactly
3. **Foreign key violation**: Verify dimension tables are built before fact/bridge tables (dbt handles dependency order via `ref()`)
4. **Unique constraint violation**: Check `unique_key` matches primary key column, verify source data has no duplicates

**Prevention**: 
- Always create Flyway migration before dbt model
- Use `uv run dbt compile` to validate SQL before `dbt build`
- Review `ref()` dependencies to ensure correct build order

### Data Quality Errors

**Problem**: CHECK constraints violated during data load (e.g., negative population, coordinates out of range).

**Detection**: dbt build fails with Postgres CHECK constraint violation error.

**Handling**:
1. Inspect source data in `slvr_l2.*` tables to identify invalid values
2. Add defensive transformation logic in dbt model (e.g., `CASE WHEN population < 0 THEN NULL ELSE population END`)
3. Consider whether constraint should be relaxed or source data needs cleaning in silver layer

**Prevention**: Add data validation tests in `slvr_l2` layer before gold transformation.

### View Cardinality Surprises

**Problem**: `gold.vw_airport_geography` returns more rows than expected (analysts confused by duplicate airports).

**Detection**: Analyst queries return multi-continent countries with airport rows appearing multiple times.

**Handling**:
1. Document view behavior clearly: one row per `(airport_id, continent_id)` combination
2. Provide example queries showing how to filter or aggregate correctly
3. Consider creating additional simplified views for common use cases (e.g., `vw_airport_primary_continent`)

**Prevention**: Include cardinality behavior in view documentation and training materials.

## Testing Strategy

### Unit Tests (Example-Based)

**Coverage Requirements**
- Each table model includes at least one unit test fixture
- Fixtures cover typical cases, edge cases, and join scenarios
- Unit tests validate transformation logic, not just data copying

**Example Unit Test Structure** (in `_gold__models.yml`)
```yaml
unit_tests:
  - name: test_gold_airport_typical_case
    model: gold_airport
    given:
      - input: ref('slvr_l2_airport')
        rows:
          - airport_id: 644048
            airport_name: "John F. Kennedy International Airport"
            country_id: 30
            iata_code: "JFK"
            longitude: -73.778889
            latitude: 40.639722
            data_source: "wikidata"
    expect:
      rows:
        - airport_id: 644_048
          airport_name: "John F. Kennedy International Airport"
          country_id: 30
          iata_code: "JFK"
          longitude: -73.778889
          latitude: 40.639722
          data_source: "wikidata"
```

**Edge Cases to Test**
- Airport with NULL `iata_code`
- Airport at coordinate extremes (longitude ±180, latitude ±90)
- Country with multiple continents (bridge table produces multiple rows)
- Country with NULL `iso3` or NULL `population`

### Integration Tests (Data Tests)

**Test Categories**

1. **Uniqueness Tests**
   - `gold.continent.continent_id` is unique
   - `gold.country.country_id` is unique
   - `gold.airport.airport_id` is unique
   - `(gold.country_continent.country_id, gold.country_continent.continent_id)` is unique

2. **Not-Null Tests**
   - All `NOT NULL` columns per schema (e.g., `airport_name`, `country_id`, `data_source`)

3. **Referential Integrity Tests**
   - `gold.airport.country_id` exists in `gold.country.country_id`
   - `gold.country_continent.country_id` exists in `gold.country.country_id`
   - `gold.country_continent.continent_id` exists in `gold.continent.continent_id`

4. **Range Tests**
   - `gold.airport.longitude` between -180 and 180
   - `gold.airport.latitude` between -90 and 90
   - `gold.continent.area_km2` >= 0
   - `gold.country.population` >= 0

**Test Execution**
```bash
uv run dbt test --select tag:gold
```

### Local Testing Workflow

**Pre-Commit Validation**
1. Run `uv run dbt compile` to validate SQL syntax
2. Run `uv run dbt parse` to validate model configuration
3. Verify Flyway migrations are numbered correctly and have descriptive comments

**Full Stack Testing**
```bash
# From repository root
docker compose down -v --remove-orphans   # clean slate
docker compose up --build                 # run full pipeline

# Verify gold layer built successfully
docker compose logs dbt | grep -i "gold"

# Inspect gold schema
docker exec -it postgres_container psql -U postgres -d postgres -c "\dt gold.*"
docker exec -it postgres_container psql -U postgres -d postgres -c "\dv gold.*"
```

**Incremental Testing**
```bash
# From dbt/ directory
uv run dbt build --select tag:gold       # build gold models only
uv run dbt test --select tag:gold        # test gold models only
uv run dbt run --select gold_airport     # rebuild single model
```

### Why Property-Based Testing Does NOT Apply

This feature involves **Infrastructure as Code (IaC)** — specifically, database schema definitions via Flyway migrations and declarative data transformations via dbt models. Property-based testing is inappropriate here because:

1. **Declarative Configuration, Not Functions**: The gold layer defines database schemas and SQL transformations, not pure functions with input/output behavior.

2. **Schema Validation, Not Logic Testing**: Correctness is verified through:
   - SQL syntax validation (Flyway migration apply succeeds)
   - Referential integrity constraints (foreign keys enforced by Postgres)
   - Data quality tests (uniqueness, not-null, range checks via dbt tests)

3. **Testing Strategy**: 
   - **Flyway migrations**: validated by successful `docker compose up` (schema apply)
   - **dbt models**: validated by unit tests (example-based fixtures) and data tests (uniqueness/referential integrity)
   - **Views**: validated by query execution (view definition compiles and returns expected columns)

4. **Alternative Testing Approaches**: 
   - **Snapshot tests**: comparing generated SQL against expected output
   - **Schema validation**: dbt's built-in `data_tests` for constraints
   - **Integration tests**: running full pipeline and inspecting database state

Property-based testing would add no value over the existing validation mechanisms for schema definitions and SQL transformations.

## Implementation Notes

### Migration Numbering

Last existing migration is `V14__Create_continent_name_mapping_table.sql`. The gold layer migrations follow sequential numbering:
- V15: `gold.continent` table
- V16: `gold.country` table
- V17: `gold.country_continent` bridge table (depends on V15, V16)
- V18: `gold.airport` fact table (depends on V16)
- V19: `gold.vw_airport_geography` view (depends on V15, V16, V17, V18)

### View Naming Convention Updates

The requirement to prefix all views with `vw_` is a new convention introduced by this design. The following documentation files must be updated:

**flyway/AGENTS.md**
Add section under "Standards and conventions":
```markdown
- **View naming**: ALL database views MUST use the `vw_` prefix (e.g., `gold.vw_airport_geography`) 
  to distinguish them from physical tables. This applies to `CREATE VIEW` statements in migrations.
```

**dbt/AGENTS.md**
Add to existing "Layer-prefixed model naming" section:
```markdown
- **View alias convention**: ALL view models MUST use `config(alias='vw_<entity>')` to match the 
  `vw_` prefix convention enforced in Flyway DDL. For example, a view model 
  `gold_vw_airport_geography.sql` sets `alias='vw_airport_geography'` so the physical view is 
  created as `gold.vw_airport_geography`.
```

### Dependency Order

dbt automatically handles build order via `ref()` dependencies, but the logical sequence is:

1. **Dimensions first**: `gold_continent.sql`, `gold_country.sql` (independent, can build in parallel)
2. **Bridge table**: `gold_country_continent.sql` (depends on dimensions)
3. **Fact table**: `gold_airport.sql` (depends on `gold.country`)
4. **Views**: `gold_vw_airport_geography.sql` (depends on all tables)

Flyway enforces similar order through foreign key constraints — dimension tables must exist before bridge/fact tables that reference them.

### Incremental Strategy Choice Rationale

**Merge for Dimensions and Facts**
- Continents, countries, and airports are relatively stable entities
- Merge strategy preserves `inserted_at` timestamps for audit trails
- Efficient for incremental updates (only changed rows are updated)
- Appropriate when entity count is large and updates are infrequent

**TRUNCATE for Bridge Table**
- Bridge table depends on continent name mapping reference data
- If mapping changes, all relationships must be reprocessed
- TRUNCATE ensures bridge table always reflects latest mapping state
- Full refresh is fast (bridge table is small relative to fact/dimension tables)

### Version Control and Release Process

Following the repository's versioning conventions:

1. **VERSION file**: Increment using semantic versioning (currently at 0.3.0, increment to 0.4.0 for gold layer)
2. **CHANGELOG.md**: Add new section under `## 0.4.0` with:
   - "Added gold layer dimensional model with fact, dimension, and bridge tables"
   - "Added `vw_airport_geography` denormalized view for analytical queries"
   - "Updated Flyway and dbt AGENTS.md with `vw_` view naming convention"
3. **Pull request**: Confirm VERSION incremented and CHANGELOG updated per `.github/pull_request_template.md`

### Testing Before Commit

Required validation steps before opening PR:

1. **Local stack test**: `docker compose up --build` completes successfully
2. **Schema inspection**: Verify all gold tables and views exist in Postgres
3. **dbt test**: `uv run dbt test --select tag:gold` passes all tests
4. **Data validation**: Query `gold.vw_airport_geography` and verify results include expected airports with geographic hierarchy
5. **Documentation review**: Confirm AGENTS.md updates are accurate and complete

