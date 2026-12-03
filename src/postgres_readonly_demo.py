"""
File: postgres_readonly_demo.py
Purpose: Verify least-privilege PostgreSQL read-only view isolation for the
         Personal Coordination Agent and evaluate DEMAT-DEMO-01 against
         external KRA truth and statutory SLA rules.
"""

import datetime
import hashlib
import json
import os
import psycopg
from psycopg.rows import dict_row


# ----------------------------------------------------------------------------
# Configuration: Connect exclusively as the least-privilege agent_reader role
# ----------------------------------------------------------------------------
DATABASE_DSN = os.getenv(
    "AGENT_READONLY_DSN",
    "postgresql://agent_reader:agent_readonly_demo_pass@localhost:5432/regulated_grievance_demo",
)

TARGET_CUSTOMER_ID = "CUST-NRI-1001"
TARGET_TICKET_ID = "DEMAT-DEMO-01"
SEBI_SCORES_STATUTORY_WINDOW_DAYS = 21


def compute_sha256_digest(payload: dict) -> str:
    """Compute a deterministic SHA-256 hex digest over canonical JSON."""
    canonical_json = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def verify_scoped_read_and_isolation(connection: psycopg.Connection) -> dict:
    """
    1. Read allowed customer-scoped view.
    2. Confirm direct access to bank_core tables is blocked.
    3. Confirm any UPDATE/INSERT mutation attempt is blocked by PostgreSQL.
    """
    with connection.cursor(row_factory=dict_row) as database_cursor:
        # Step A: Authorized scoped SELECT on read-only view
        database_cursor.execute(
            """
            SELECT
                ticket_id,
                customer_id,
                pan_masked,
                residency_status,
                internal_kyc_flag,
                dp_account_masked,
                portal_visibility,
                depository_status,
                bank_claimed_status,
                bank_hold_reason,
                interim_notice_text,
                promised_update_date,
                opened_at_utc,
                last_bank_update_utc
            FROM agent_readonly.v_customer_demat_case_context
            WHERE customer_id = %s
              AND ticket_id = %s;
            """,
            (TARGET_CUSTOMER_ID, TARGET_TICKET_ID),
        )
        case_record = database_cursor.fetchone()
        if case_record is None:
            raise RuntimeError("Expected case record not found in scoped view.")

        print("[PASS] Scoped SELECT succeeded on agent_readonly.v_customer_demat_case_context")

        # Step B: Negative test — direct read on bank_core table must fail
        try:
            database_cursor.execute("SELECT * FROM bank_core.service_tickets;")
            raise AssertionError("SECURITY FAILURE: agent_reader read bank_core directly!")
        except psycopg.errors.InsufficientPrivilege:
            connection.rollback()
            print("[PASS] Direct SELECT on bank_core.service_tickets blocked (InsufficientPrivilege)")

        # Step C: Negative test — mutation attempt must fail
        try:
            database_cursor.execute(
                """
                UPDATE agent_readonly.v_customer_demat_case_context
                SET bank_claimed_status = 'CLOSED'
                WHERE ticket_id = %s;
                """,
                (TARGET_TICKET_ID,),
            )
            raise AssertionError("SECURITY FAILURE: agent_reader mutated data!")
        except (
            psycopg.errors.ReadOnlySqlTransaction,
            psycopg.errors.InsufficientPrivilege,
            psycopg.errors.ObjectNotInPrerequisiteState,
        ):
            connection.rollback()
            print("[PASS] Mutation attempt blocked (ReadOnly / InsufficientPrivilege / Non-updatable view)")
        return dict(case_record)


def evaluate_grievance_rules(bank_snapshot: dict) -> dict:
    """
    Cross-check the read-only bank view against authoritative external CVL KRA
    proof and compute deterministic SLA & anti-gaming outcomes.
    """
    external_kra_proof = {
        "source": "CVL_KRA",
        "pan_masked": bank_snapshot["pan_masked"],
        "kra_status": "VALIDATED",
        "kra_reference_id": "CVL-998811",
        "verified_at_utc": "2026-11-11T08:15:00Z",
    }

    # Anti-gaming check: Bank claims AWAITING_CUSTOMER for KYC while CVL KRA is VALIDATED
    hold_rejected = (
        bank_snapshot["bank_claimed_status"] == "AWAITING_CUSTOMER"
        and external_kra_proof["kra_status"] == "VALIDATED"
    )

    # Evaluate statutory clock as of Day 22 (2026-12-02)
    evaluation_time_utc = datetime.datetime(2026, 12, 2, 12, 0, 0, tzinfo=datetime.timezone.utc)
    opened_time_utc = bank_snapshot["opened_at_utc"]
    elapsed_days = (evaluation_time_utc - opened_time_utc).days
    sla_breached = elapsed_days > SEBI_SCORES_STATUTORY_WINDOW_DAYS

    audit_manifest = {
        "case_id": bank_snapshot["ticket_id"],
        "customer_id": bank_snapshot["customer_id"],
        "dp_account_masked": bank_snapshot["dp_account_masked"],
        "bank_internal_kyc_flag": bank_snapshot["internal_kyc_flag"],
        "bank_claimed_status": bank_snapshot["bank_claimed_status"],
        "external_kra_proof": external_kra_proof,
        "anti_gaming_hold_rejected": hold_rejected,
        "interim_notice_logged_without_clock_reset": bool(bank_snapshot["interim_notice_text"]),
        "statutory_window_days": SEBI_SCORES_STATUTORY_WINDOW_DAYS,
        "elapsed_days": elapsed_days,
        "regulatory_sla_breached": sla_breached,
        "next_orchestration_state": "ESCALATION_PENDING_APPROVAL",
        "requires_explicit_customer_signoff": True,
    }
    audit_manifest["lineage_sha256"] = compute_sha256_digest(audit_manifest)
    return audit_manifest


def main() -> None:
    """Run the end-to-end PostgreSQL read-only isolation and lineage check."""
    with psycopg.connect(DATABASE_DSN) as connection:
        bank_snapshot = verify_scoped_read_and_isolation(connection)
        audit_manifest = evaluate_grievance_rules(bank_snapshot)

    print("\n--- Immutable Lineage Evaluation Output ---")
    print(json.dumps(audit_manifest, indent=2, default=str))


if __name__ == "__main__":
    main()