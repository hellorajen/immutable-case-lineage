-- 001_create_case_ledger.sql
-- Append-only immutable case state ledger

CREATE TABLE IF NOT EXISTS case_ledger (
    case_id VARCHAR(64) NOT NULL,
    step_sequence INTEGER NOT NULL CHECK (step_sequence >= 1),
    state_id VARCHAR(128) NOT NULL UNIQUE,
    parent_state_id VARCHAR(128) NULL,
    timestamp_utc TIMESTAMP WITH TIME ZONE NOT NULL,
    policy_version_hash VARCHAR(128) NOT NULL,
    event_type VARCHAR(100) NOT NULL,
    source_system VARCHAR(100) NOT NULL,
    event_payload_hash VARCHAR(128) NOT NULL,
    actor_type VARCHAR(32) NOT NULL,
    actor_id VARCHAR(100) NOT NULL,
    role_queue VARCHAR(100) NOT NULL,
    owner_queue VARCHAR(100) NOT NULL,
    status VARCHAR(64) NOT NULL,
    sla_due_at TIMESTAMP WITH TIME ZONE NOT NULL,
    evidence_hashes JSONB NOT NULL DEFAULT '[]'::jsonb,
    gate_required BOOLEAN NOT NULL DEFAULT FALSE,
    gate_type VARCHAR(64) NOT NULL DEFAULT 'NONE',
    approval_status VARCHAR(32) NOT NULL DEFAULT 'BYPASSED',
    approved_by VARCHAR(100) NULL,
    PRIMARY KEY (case_id, step_sequence)
);
