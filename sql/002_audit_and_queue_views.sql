-- 002_audit_and_queue_views.sql
-- View returning only the latest immutable snapshot per case

CREATE OR REPLACE VIEW vw_latest_case_state AS
WITH ranked_snapshots AS (
    SELECT
        *,
        ROW_NUMBER() OVER (
            PARTITION BY case_id
            ORDER BY step_sequence DESC
        ) AS rn
    FROM case_ledger
)
SELECT
    case_id,
    step_sequence,
    state_id,
    parent_state_id,
    timestamp_utc,
    owner_queue,
    status,
    sla_due_at,
    gate_required,
    approval_status,
    approved_by
FROM ranked_snapshots
WHERE rn = 1;
