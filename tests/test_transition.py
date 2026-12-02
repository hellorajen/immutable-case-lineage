import datetime
import pytest
from src.lineage_core.transition import TransitionValidationError, apply_case_transition


def make_initial_state() -> dict:
    return {
        "case_id": "00481",
        "step_sequence": 1,
        "state_id": "SNAP-00481-v1",
        "parent_state_id": None,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "policy_version_hash": "sha256-pol-v1",
        "trigger_event": {
            "event_type": "CASE_SUBMITTED",
            "source_system": "CUSTOMER_PORTAL",
            "event_payload_hash": "abc123",
        },
        "actor": {
            "actor_type": "HUMAN_USER",
            "actor_id": "CUST-901",
            "role_queue": "EXTERNAL_INTAKE",
        },
        "state_payload": {
            "owner_queue": "AI_COORD_QUEUE",
            "status": "OPEN",
            "sla_due_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "evidence_hashes": ["doc-hash-1"],
        },
        "approval_gate": {
            "gate_required": False,
            "gate_type": "NONE",
            "approval_status": "BYPASSED",
            "approved_by": None,
        },
    }


def test_pure_transition_does_not_mutate_prior_state():
    state_v1 = make_initial_state()
    event = {
        "event_type": "EVIDENCE_VERIFIED",
        "source_system": "AI_COORDINATOR",
        "confidence_score": 0.99,
        "new_evidence_hashes": ["doc-hash-2"],
    }
    actor = {
        "actor_type": "AI_AGENT",
        "actor_id": "COORD-BOT-01",
        "role_queue": "AI_COORD_QUEUE",
    }

    state_v2 = apply_case_transition(
        current_state=state_v1,
        event=event,
        actor=actor,
        next_owner_queue="CUSTODY_SPEC_L2",
        next_status="IN_PROGRESS",
        sla_minutes=240,
        gate_required=True,
    )

    assert state_v1["step_sequence"] == 1
    assert state_v1["state_payload"]["owner_queue"] == "AI_COORD_QUEUE"
    assert state_v2["step_sequence"] == 2
    assert state_v2["parent_state_id"] == "SNAP-00481-v1"
    assert state_v2["approval_gate"]["approval_status"] == "PENDING"


def test_pending_approval_gate_blocks_unauthorized_advance():
    state_v1 = make_initial_state()
    state_v1["approval_gate"] = {
        "gate_required": True,
        "gate_type": "HUMAN_LEDGER_SIGNOFF",
        "approval_status": "PENDING",
        "approved_by": None,
    }

    with pytest.raises(TransitionValidationError):
        apply_case_transition(
            current_state=state_v1,
            event={"event_type": "AUTO_CLOSE_ATTEMPT", "source_system": "AI_COORDINATOR"},
            actor={"actor_type": "AI_AGENT", "actor_id": "COORD-BOT-01", "role_queue": "AI_COORD_QUEUE"},
            next_owner_queue="CASE_CLOSED",
            next_status="CLOSED",
            sla_minutes=60,
        )
