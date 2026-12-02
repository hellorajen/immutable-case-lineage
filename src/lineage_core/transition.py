"""
Pure-function immutable state transition engine: State_{t+1} = F(State_t, Event).
Never mutates prior state snapshots in place.
"""

import copy
import datetime
import hashlib
import json
from typing import Any, Dict, Optional


class TransitionValidationError(ValueError):
    """Raised when a proposed state transition violates lineage or control rules."""


def compute_sha256_digest(payload: Dict[str, Any]) -> str:
    """Return a deterministic SHA-256 hex digest for a JSON-serializable dictionary."""
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def apply_case_transition(
    current_state: Dict[str, Any],
    event: Dict[str, Any],
    actor: Dict[str, str],
    next_owner_queue: str,
    next_status: str,
    sla_minutes: int,
    gate_required: bool = False,
    policy_version_hash: Optional[str] = None,
    min_confidence_threshold: float = 0.95,
) -> Dict[str, Any]:
    """
    Pure transition function: State_{t+1} = F(State_t, Event).

    Applies deterministic circuit breakers:
    - Blocks progression if a prior mandatory human approval gate is still PENDING.
    - Routes to HUMAN_REVIEW_REQUIRED if AI extraction confidence < min_confidence_threshold.
    - Emits a brand-new versioned snapshot linked to parent_state_id.
    """
    prior_snapshot = copy.deepcopy(current_state)

    # Guardrail 1: Enforce prior human approval gate before advancing workflow
    prior_gate = prior_snapshot.get("approval_gate", {})
    if prior_gate.get("gate_required") and prior_gate.get("approval_status") == "PENDING":
        if event.get("event_type") != "HUMAN_GATE_DECISION":
            raise TransitionValidationError(
                f"Cannot advance state {prior_snapshot['state_id']}: human approval gate is PENDING."
            )

    # Guardrail 2: Low-confidence AI extraction circuit breaker
    confidence_score = event.get("confidence_score")
    effective_owner_queue = next_owner_queue
    effective_status = next_status
    if confidence_score is not None and confidence_score < min_confidence_threshold:
        effective_owner_queue = "SPECIALIST_REVIEW_QUEUE"
        effective_status = "HUMAN_REVIEW_REQUIRED"

    next_step = int(prior_snapshot["step_sequence"]) + 1
    case_id = prior_snapshot["case_id"]
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    event_digest = compute_sha256_digest(event)

    existing_hashes = list(prior_snapshot.get("state_payload", {}).get("evidence_hashes", []))
    incoming_hashes = list(event.get("new_evidence_hashes", []))

    new_snapshot: Dict[str, Any] = {
        "case_id": case_id,
        "step_sequence": next_step,
        "state_id": f"SNAP-{case_id}-v{next_step}",
        "parent_state_id": prior_snapshot["state_id"],
        "timestamp_utc": now_utc.isoformat(),
        "policy_version_hash": policy_version_hash or prior_snapshot.get("policy_version_hash", "UNSPECIFIED"),
        "trigger_event": {
            "event_type": event["event_type"],
            "source_system": event["source_system"],
            "event_payload_hash": event_digest,
        },
        "actor": {
            "actor_type": actor["actor_type"],
            "actor_id": actor["actor_id"],
            "role_queue": actor["role_queue"],
        },
        "state_payload": {
            "owner_queue": effective_owner_queue,
            "status": effective_status,
            "sla_due_at": (now_utc + datetime.timedelta(minutes=sla_minutes)).isoformat(),
            "evidence_hashes": existing_hashes + incoming_hashes,
        },
        "approval_gate": {
            "gate_required": gate_required,
            "gate_type": "HUMAN_LEDGER_SIGNOFF" if gate_required else "NONE",
            "approval_status": "PENDING" if gate_required else "BYPASSED",
            "approved_by": None,
        },
    }
    return new_snapshot
