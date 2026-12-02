"""
SLA & Regulatory Clock Engine for Immutable Case Lineage.
- Enforces anti-gaming checks against false AWAITING_CUSTOMER holds.
- Tracks statutory deadlines (e.g., 21 calendar days for SEBI SCORES 2.0,
  30 calendar days for RBI Integrated Ombudsman Scheme).
- Evaluates parallel DAG branch join-barriers before parent step progression.
"""

import datetime
from typing import Any, Dict, List
from src.lineage_core.transition import TransitionValidationError, apply_case_transition


STATUTORY_SLA_DAYS: Dict[str, int] = {
    "SEBI_SCORES": 21,
    "RBI_OMBUDSMAN": 30,
    "INTERNAL_STANDARD": 7,
}


def has_verified_kyc_evidence(current_state: Dict[str, Any]) -> bool:
    """Return True if the snapshot already contains verified KRA/KYC evidence hashes."""
    evidence_hashes = current_state.get("state_payload", {}).get("evidence_hashes", [])
    return any(str(h).startswith("kra-verified:") or str(h).startswith("sha256-kra-") for h in evidence_hashes)


def evaluate_hold_or_sla_transition(
    current_state: Dict[str, Any],
    proposed_status: str,
    proposed_reason: str,
    elapsed_days: float,
    regime: str = "SEBI_SCORES",
    actor: Dict[str, str] | None = None,
) -> Dict[str, Any]:
    """
    Evaluate a proposed status update (such as an AWAITING_CUSTOMER hold) and check
    statutory SLA thresholds.

    - Blocks false AWAITING_CUSTOMER clock-pauses when authoritative KRA verification
      is already recorded in evidence_hashes.
    - Detects statutory SLA breaches (21 days for SEBI_SCORES, 30 days for RBI_OMBUDSMAN)
      and opens a mandatory human approval gate for regulatory escalation.
    """
    effective_actor = actor or {
        "actor_type": "AI_AGENT",
        "actor_id": "SLA-WATCHDOG-01",
        "role_queue": "GOVERNANCE_SLA_ENGINE",
    }

    normalized_status = proposed_status.strip().upper()
    normalized_regime = regime.strip().upper()
    statutory_limit_days = STATUTORY_SLA_DAYS.get(normalized_regime, 21)

    # Anti-gaming check: block false "waiting on customer" clock stops
    if normalized_status == "AWAITING_CUSTOMER" and has_verified_kyc_evidence(current_state):
        return apply_case_transition(
            current_state=current_state,
            event={
                "event_type": "FALSE_CUSTOMER_HOLD_REJECTED",
                "source_system": "SLA_WATCHDOG",
                "payload": {
                    "rejected_status": normalized_status,
                    "stated_reason": proposed_reason,
                    "control_finding": "Authoritative KRA KYC verification already on file; SLA clock remains active.",
                },
            },
            actor=effective_actor,
            next_owner_queue=current_state["state_payload"]["owner_queue"],
            next_status="SLA_ACTIVE_HOLD_REJECTED",
            sla_minutes=240,
            gate_required=False,
        )

    # Statutory SLA breach check
    if elapsed_days >= statutory_limit_days:
        authority_label = "SEBI_SCORES_2_0" if normalized_regime == "SEBI_SCORES" else "RBI_CMS_OMBUDSMAN"
        return apply_case_transition(
            current_state=current_state,
            event={
                "event_type": "REGULATORY_SLA_BREACHED",
                "source_system": "SLA_WATCHDOG",
                "payload": {
                    "regime": normalized_regime,
                    "elapsed_days": elapsed_days,
                    "statutory_limit_days": statutory_limit_days,
                    "recommended_authority": authority_label,
                    "reason": proposed_reason,
                },
            },
            actor=effective_actor,
            next_owner_queue="REGULATORY_ESCALATION_REVIEW",
            next_status=f"SLA_BREACHED_{authority_label}",
            sla_minutes=60,
            gate_required=True,
        )

    # Normal SLA-compliant progression
    remaining_minutes = max(60, int((statutory_limit_days - elapsed_days) * 24 * 60))
    return apply_case_transition(
        current_state=current_state,
        event={
            "event_type": "SLA_STATUS_EVALUATED",
            "source_system": "SLA_WATCHDOG",
            "payload": {
                "regime": normalized_regime,
                "elapsed_days": elapsed_days,
                "statutory_limit_days": statutory_limit_days,
                "reason": proposed_reason,
            },
        },
        actor=effective_actor,
        next_owner_queue=current_state["state_payload"]["owner_queue"],
        next_status=normalized_status,
        sla_minutes=remaining_minutes,
        gate_required=False,
    )


def verify_dag_join_barrier(branch_states: List[Dict[str, Any]], required_terminal_status: str = "VERIFIED") -> bool:
    """
    Verify that all parallel child verification branches have reached the required
    terminal status before allowing a parent join transition.
    """
    if not branch_states:
        raise TransitionValidationError("Cannot evaluate DAG join barrier with zero child branches.")
    return all(
        branch.get("state_payload", {}).get("status") == required_terminal_status
        for branch in branch_states
    )
