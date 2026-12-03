-- ============================================================================
-- File: sql/001_bank_core_and_readonly_views.sql
-- Purpose: Provision simulated bank core tables, seed the DEMAT-DEMO-01
--          walkthrough scenario, and expose customer-scoped read-only views.
-- ============================================================================

-- Separate schemas to enforce strict privilege boundaries
CREATE SCHEMA IF NOT EXISTS bank_core;
CREATE SCHEMA IF NOT EXISTS agent_readonly;

-- Revoke default PUBLIC privileges on both schemas
REVOKE ALL ON SCHEMA bank_core FROM PUBLIC;
REVOKE ALL ON SCHEMA agent_readonly FROM PUBLIC;

-- ----------------------------------------------------------------------------
-- 1. Bank Core Master & Operational Tables (Restricted to Bank Internal Systems)
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS bank_core.service_tickets CASCADE;
DROP TABLE IF EXISTS bank_core.demat_accounts CASCADE;
DROP TABLE IF EXISTS bank_core.customers CASCADE;

CREATE TABLE bank_core.customers (
    customer_id          VARCHAR(32) PRIMARY KEY,
    full_name            VARCHAR(120) NOT NULL,
    pan_masked           VARCHAR(16) NOT NULL,
    residency_status     VARCHAR(24) NOT NULL,
    internal_kyc_flag    VARCHAR(32) NOT NULL,
    updated_at_utc       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE bank_core.demat_accounts (
    demat_id             VARCHAR(32) PRIMARY KEY,
    customer_id          VARCHAR(32) NOT NULL REFERENCES bank_core.customers(customer_id),
    dp_account_masked    VARCHAR(32) NOT NULL,
    portal_visibility    VARCHAR(32) NOT NULL,
    depository_status    VARCHAR(32) NOT NULL,
    as_of_utc            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE bank_core.service_tickets (
    ticket_id                 VARCHAR(32) PRIMARY KEY,
    customer_id               VARCHAR(32) NOT NULL REFERENCES bank_core.customers(customer_id),
    demat_id                  VARCHAR(32) NOT NULL REFERENCES bank_core.demat_accounts(demat_id),
    category                  VARCHAR(64) NOT NULL,
    bank_claimed_status       VARCHAR(40) NOT NULL,
    bank_hold_reason          TEXT,
    interim_notice_text       TEXT,
    promised_update_date      DATE,
    opened_at_utc             TIMESTAMPTZ NOT NULL,
    last_bank_update_utc      TIMESTAMPTZ NOT NULL
);

-- ----------------------------------------------------------------------------
-- 2. Seed Data Matching Walkthrough Case DEMAT-DEMO-01
-- ----------------------------------------------------------------------------
INSERT INTO bank_core.customers (
    customer_id, full_name, pan_masked, residency_status, internal_kyc_flag, updated_at_utc
) VALUES (
    'CUST-NRI-1001',
    'Rajen Babubhai Choudhari',
    'ABCDE1234F',
    'NRI_CANADA',
    'KYC_EXPIRED_IN_PORTAL',
    '2026-11-10T09:00:00Z'
);

INSERT INTO bank_core.demat_accounts (
    demat_id, customer_id, dp_account_masked, portal_visibility, depository_status, as_of_utc
) VALUES (
    'DEMAT-8841',
    'CUST-NRI-1001',
    'IN300XXX-XXXX4821',
    'HIDDEN_IN_PORTAL',
    'ACTIVE_AT_DEPOSITORY',
    '2026-11-10T09:05:00Z'
);

INSERT INTO bank_core.service_tickets (
    ticket_id,
    customer_id,
    demat_id,
    category,
    bank_claimed_status,
    bank_hold_reason,
    interim_notice_text,
    promised_update_date,
    opened_at_utc,
    last_bank_update_utc
) VALUES (
    'DEMAT-DEMO-01',
    'CUST-NRI-1001',
    'DEMAT-8841',
    'DEMAT_PORTAL_VISIBILITY_AND_KYC_MISMATCH',
    'AWAITING_CUSTOMER',
    'Physical KYC documents required via courier to Mumbai HQ',
    'We wish to inform you that your case is still under investigation and we will further update you within December 10, 2026',
    '2026-12-10',
    '2026-11-10T10:00:00Z',
    '2026-11-15T14:30:00Z'
);

-- ----------------------------------------------------------------------------
-- 3. Customer-Scoped Read-Only View (Exposed to Personal AI Agent)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW agent_readonly.v_customer_demat_case_context AS
SELECT
    ticket.ticket_id,
    customer.customer_id,
    customer.pan_masked,
    customer.residency_status,
    customer.internal_kyc_flag,
    demat.dp_account_masked,
    demat.portal_visibility,
    demat.depository_status,
    ticket.category,
    ticket.bank_claimed_status,
    ticket.bank_hold_reason,
    ticket.interim_notice_text,
    ticket.promised_update_date,
    ticket.opened_at_utc,
    ticket.last_bank_update_utc
FROM bank_core.service_tickets AS ticket
INNER JOIN bank_core.customers AS customer
    ON ticket.customer_id = customer.customer_id
INNER JOIN bank_core.demat_accounts AS demat
    ON ticket.demat_id = demat.demat_id;

-- ----------------------------------------------------------------------------
-- 4. Least-Privilege Grants for agent_reader
-- ----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA agent_readonly TO agent_reader;
GRANT SELECT ON agent_readonly.v_customer_demat_case_context TO agent_reader;

-- Explicitly ensure agent_reader has zero access to bank_core schema or tables
REVOKE ALL ON SCHEMA bank_core FROM agent_reader;
REVOKE ALL ON ALL TABLES IN SCHEMA bank_core FROM agent_reader;