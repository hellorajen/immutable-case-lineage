import datetime
import pytest
from src.lineage_core.sla_engine import (
    evaluate_hold_or_sla_transition,
    verify_dag_join_barrier,
)
from src.lineage_core.transition import TransitionValidationError


def _sample_verified_kyc_state() -> dict:
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    return {
        "case_id": "DEMAT-2026-01",
        "step_sequence": 2,
        "state_id": "SNAP-DEMAT-2026-01-v2",
        "parent_state_id": "SNAP-DEMAT-2026-01-v1",
        "timestamp_utc": now,
        "policy_version_hash": "sha256-sebi-rbi-2026",
        "trigger_event": {
            "event_type": "KRA_KYC_STATUS_VERIFIED",
            "source_system": "CVL_KRA",
            "event_payload_hash": "hash-v2",
        },
        "actor": {
            "actor_type": "AI_AGENT",
            "actor_id": "KYC-AGENT-01",
            "role_queue": "COORDINATION_PLANE",
        },
        "state_payload": {
            "owner_queue": "INSTITUTION_DP_OPERATIONS",
            "status": "KYC_VERIFIED_ON_KRA",
            "sla_due_at": now,
            "evidence_hashes": ["intake:1111", "kra-verified:9999"],
        },
        "approval_gate": {
            "gate_required": False,
            "gate_type": "NONE",
            "approval_status": "BYPASSED",
            "approved_by": None,
        },
    }


def test_false_awaiting_customer_hold_rejected_when_kra_verified():
    v2 = _sample_verified_kyc_state()
    v3 = evaluate_hold_or_sla_transition(
        current_state=v2,
        proposed_status="AWAITING_CUSTOMER",
        proposed_reason="Send physical KYC documents to Mumbai HQ",
        elapsed_days=5,
        regime="SEBI_SCORES",
    )
    assert v3["step_sequence"] == 3
    assert v3["trigger_event"]["event_type"] == "FALSE_CUSTOMER_HOLD_REJECTED"
    assert v3["state_payload"]["status"] == "SLA_ACTIVE_HOLD_REJECTED"


def test_sebi_21_day_breach_opens_human_escalation_gate():
    v2 = _sample_verified_kyc_state()
    v3 = evaluate_hold_or_sla_transition(
        current_state=v2,
        proposed_status="IN_PROGRESS",
        proposed_reason="Still under internal review",
        elapsed_days=22,
        regime="SEBI_SCORES",
    )
    assert v3["trigger_event"]["event_type"] == "REGULATORY_SLA_BREACHED"
    assert v3["state_payload"]["status"] == "SLA_BREACHED_SEBI_SCORES_2_0"
    assert v3["approval_gate"]["gate_required"] is True
    assert v3["approval_gate"]["approval_status"] == "PENDING"


def test_dag_join_barrier_requires_all_branches_verified():
    b1 = {"state_payload": {"status": "VERIFIED"}}
    b2 = {"state_payload": {"status": "PENDING"}}
    assert verify_dag_join_barrier([b1, b2]) is False
    b2["state_payload"]["status"] = "VERIFIED"
    assert verify_dag_join_barrier([b1, b2]) is True
    with pytest.raises(TransitionValidationError):
        verify_dag_join_barrier([])
