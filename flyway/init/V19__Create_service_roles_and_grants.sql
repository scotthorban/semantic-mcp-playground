-- Implements a least-privilege access control model for the three services that interact with
-- the database: data_ingestion (writes to bronze), dbt (reads bronze, writes to silver/gold),
-- and mcp (reads from gold). Each service gets a dedicated role with only the permissions it
-- requires, replacing the previous approach where everything connected as the postgres superuser.

-- Create the three service roles with LOGIN privilege and passwords matching their role names
-- (acceptable for a local-only development stack).
CREATE ROLE data_ingestion_user WITH LOGIN PASSWORD 'data_ingestion_user';
CREATE ROLE dbt_user WITH LOGIN PASSWORD 'dbt_user';
CREATE ROLE mcp_user WITH LOGIN PASSWORD 'mcp_user';

-- Grant schema USAGE (prerequisite for accessing objects within a schema).
-- data_ingestion_user: bronze only
GRANT USAGE ON SCHEMA brnz TO data_ingestion_user;

-- dbt_user: bronze (read), silver and gold (read-write)
GRANT USAGE ON SCHEMA brnz, slvr_l1, slvr_l2, gold TO dbt_user;

-- mcp_user: gold only (read)
GRANT USAGE ON SCHEMA gold TO mcp_user;

-- Grant permissions on existing tables.
-- data_ingestion_user: full DML on bronze tables (including TRUNCATE for truncate-and-load pattern)
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA brnz TO data_ingestion_user;

-- dbt_user: read-only on bronze
GRANT SELECT ON ALL TABLES IN SCHEMA brnz TO dbt_user;

-- dbt_user: full DML on silver and gold (including TRUNCATE for dbt pre_hook='TRUNCATE TABLE')
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA slvr_l1 TO dbt_user;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA slvr_l2 TO dbt_user;
GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA gold TO dbt_user;

-- mcp_user: read-only on gold (tables and views)
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO mcp_user;

-- Set up default privileges for future tables created by the postgres role (Flyway migrations).
-- This ensures newly created tables automatically inherit the correct permissions without requiring
-- a follow-up grant migration.

-- data_ingestion_user: future bronze tables
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA brnz
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO data_ingestion_user;

-- dbt_user: future bronze tables (read-only)
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA brnz
    GRANT SELECT ON TABLES TO dbt_user;

-- dbt_user: future silver and gold tables (full DML)
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA slvr_l1
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO dbt_user;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA slvr_l2
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO dbt_user;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA gold
    GRANT SELECT, INSERT, UPDATE, DELETE, TRUNCATE ON TABLES TO dbt_user;

-- mcp_user: future gold tables (read-only)
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA gold
    GRANT SELECT ON TABLES TO mcp_user;
