-- Migration: V20__Create_dagster_schema.sql
-- Description: Create dagster schema and dagster_user role for Dagster metadata storage
--
-- This migration creates the infrastructure for Dagster orchestration metadata:
-- - dagster schema: stores run history, event logs, schedules, and asset keys
-- - dagster_user role: service account with read-write access to dagster schema only
--
-- Dagster automatically creates its own tables in this schema on first startup:
-- - runs: pipeline run metadata (status, timestamps, tags)
-- - run_tags: key-value tags for filtering runs
-- - event_logs: structured event log for each run
-- - asset_keys: registry of materialized assets
-- - secondary_indexes: query optimization indexes
-- - Additional tables for schedules, sensors (not used in MVP)

-- Create dagster schema for Dagster orchestration metadata
CREATE SCHEMA IF NOT EXISTS dagster;

COMMENT ON SCHEMA dagster IS 'Dagster orchestration metadata: run history, event logs, schedules, sensors';

-- Create dagster_user role
-- Pattern: DO block with IF NOT EXISTS check, matching V19__Create_service_roles.sql
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'dagster_user') THEN
        CREATE ROLE dagster_user LOGIN PASSWORD 'dagster_user';
    END IF;
END
$$;

COMMENT ON ROLE dagster_user IS 'Service role for Dagster orchestration service with read-write access to dagster schema only';

-- Grant schema-level permissions to dagster_user
GRANT USAGE ON SCHEMA dagster TO dagster_user;
GRANT CREATE ON SCHEMA dagster TO dagster_user;

-- Grant permissions on all existing tables and sequences in dagster schema
-- (Initially empty, but Dagster will create tables on startup)
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA dagster TO dagster_user;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA dagster TO dagster_user;

-- Set default privileges for future tables and sequences created by dagster_user
-- This ensures dagster_user owns the tables it creates
ALTER DEFAULT PRIVILEGES FOR ROLE dagster_user IN SCHEMA dagster GRANT ALL PRIVILEGES ON TABLES TO dagster_user;
ALTER DEFAULT PRIVILEGES FOR ROLE dagster_user IN SCHEMA dagster GRANT ALL PRIVILEGES ON SEQUENCES TO dagster_user;

-- Set default privileges for future tables and sequences created by postgres superuser
-- This ensures Dagster-created tables inherit correct permissions if created by postgres
ALTER DEFAULT PRIVILEGES IN SCHEMA dagster GRANT ALL PRIVILEGES ON TABLES TO dagster_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA dagster GRANT ALL PRIVILEGES ON SEQUENCES TO dagster_user;
