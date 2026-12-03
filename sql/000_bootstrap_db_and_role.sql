-- ============================================================================
-- File: sql/000_bootstrap_db_and_role.sql
-- Purpose: Create the target database and least-privilege read-only role
--          for the Personal Coordination Agent.
-- ============================================================================

-- 1. Create the dedicated project database
CREATE DATABASE regulated_grievance_demo;

-- 2. Create a dedicated read-only login role (no superuser, no createdb, no createrole)
DROP ROLE IF EXISTS agent_reader;
CREATE ROLE agent_reader
    LOGIN
    PASSWORD 'agent_readonly_demo_pass'
    NOSUPERUSER
    NOCREATEDB
    NOCREATEROLE
    NOINHERIT;

-- 3. Enforce read-only transactions by default for this role
ALTER ROLE agent_reader SET default_transaction_read_only = on;

-- 4. Allow connection to the new database
GRANT CONNECT ON DATABASE regulated_grievance_demo TO agent_reader;