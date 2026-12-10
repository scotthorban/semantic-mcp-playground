-- Migration: V21__Set_dagster_user_search_path.sql
-- Description: Set default search_path for dagster_user to use dagster schema
--
-- This migration configures the dagster_user role to default to the dagster schema
-- instead of public, ensuring Dagster creates all its tables in the correct schema.

-- Set default search_path for dagster_user to dagster schema
ALTER ROLE dagster_user SET search_path TO dagster;

COMMENT ON ROLE dagster_user IS 'Service role for Dagster orchestration service with read-write access to dagster schema only. Default search_path set to dagster.';
