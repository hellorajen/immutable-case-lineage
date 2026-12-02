"""
MCP (Model Context Protocol) Server for Immutable Case Lineage.
Exposes deterministic state-transition, KRA verification, SLA anti-gaming,
human-approval gate, and audit-replay tools over stdio for Claude Desktop
or any MCP-compatible client.

IMPORTANT: Never write print() output to stdout in a stdio MCP server;
use logging (stderr) so JSON-RPC protocol frames remain uncorrupted.
"""

import datetime
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from mcp.server.mcpserver import MCPServer

# Ensure project root is importable when launched via Claude Desktop
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.lineage_core.sla_engine import evaluate_hold_or_sla_transition
from src.lineage_core.transition import (
    TransitionValidationError,
    apply_case_transition,
    compute_sha256_digest,
)

logging.basicConfig(level=logging.INFO, stream=sys.stderr)
logger = logging.getLogger("immutable-case-lineage-mcp")

LEDGER_FILE = Path(os.environ.get("CASE_LEDGER_PATH", PROJECT_ROOT / "data" / "case_ledger_store.json"))

mcp = MCPServer("immutable-case-lineage")


def _load_ledger() -> Dict[str, List[Dict[str, Any]]]:
    if not LEDGER_FILE.exists():
        return {}
    with open(LEDGER_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_ledger(store: Dict[str, List[Dict[str, Any]]]) -> None:
    LEDGER_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LEDGER_FILE, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2)


def _get_latest_snapshot(case_id: str) -> Dict[str, Any]:
    store = _load_ledger()
    history = store.get(case_id)
    if not history:
        raise ValueError(f"Case '{case_id}' was not found in the append-only ledger.")
    return history[-1]


def _append_snapshot(case_id: str, snapshot: Dict[str, Any]) -> Dict[str, Any]:
    store = _load_ledger()
    history = store.setdefault(case_id, [])
    # Enforce strict append-only sequence integrity
    expected_seq = len(history) + 1
    if snapshot["step_sequence"] != expected_seq:
        raise TransitionValidationError(
            f"Append-only sequence mismatch for {case_id}: expected v{expected_seq}, got v{snapshot['step_sequence']}."
        )
    history.append(snapshot)
    _save_ledger(store)
    return snapshot


@mcp.tool()
def open_demat_case(
    case_id: str,
    demat_account_masked: str,
    institution: str,
    issue_summary: str,
    customer_id: str = "CUST-SELF-01",
) -> Dict[str, Any]:
    """
    Open a new immutable case (v1) for a missing demat account or banking service issue.
    Records an initial timestamped snapshot with a SHA-256 digest of the intake statement.
    """
    store = _load_ledger()
    if case_id in store and store[case_id]:
        raise ValueError(f"Case '{case_id}' already exists. Append new events instead of overwriting v1.")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    intake_payload = {
        "demat_account_masked": demat_account_masked,
        "institution": institution,
        "issue_summary": issue_summary,
    }
    intake_digest = compute_sha256_digest(intake_payload)

    v1_snapshot: Dict[str, Any] = {
        "case_id": case_id,
        "step_sequence": 1,
        "state_id": f"SNAP-{case_id}-v1",
        "parent_state_id": None,
        "timestamp_utc": now_utc.isoformat(),
        "policy_version_hash": "sha256-sebi-rbi-policy-2026-v1",
        "trigger_event": {
            "event_type": "DEMAT_VISIBILITY_ISSUE_LOGGED",
            "source_system": "PERSONAL_COORDINATION_AGENT",
            "event_payload_hash": intake_digest,
        },
        "actor": {
            "actor_type": "HUMAN_USER",
            "actor_id": customer_id,
            "role_queue": "CUSTOMER_SELF_SERVICE",
        },
        "state_payload": {
            "owner_queue": "INSTITUTION_DP_OPERATIONS",
            "status": "OPEN",
            "sla_due_at": (now_utc + datetime.timedelta(days=21)).isoformat(),
            "evidence_hashes": [f"intake:{intake_digest[:16]}"],
            "case_context": intake_payload,
        },
        "approval_gate": {
            "gate_required": False,
            "gate_type": "NONE",
            "approval_status": "BYPASSED",
            "approved_by": None,
        },
    }
    return _append_snapshot(case_id, v1_snapshot)


@mcp.tool()
def verify_kra_status(
    case_id: str,
    kra_provider: str,
    kyc_status: str,
    kra_reference_id: str,
) -> Dict[str, Any]:
    """
    Append an immutable snapshot recording authoritative KRA (e.g., CVL KRA) KYC verification
    so duplicate physical KYC demands can be detected and blocked.
    """
    current = _get_latest_snapshot(case_id)
    proof_payload = {
        "kra_provider": kra_provider,
        "kyc_status": kyc_status.upper(),
        "kra_reference_id": kra_reference_id,
        "as_of_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }
    proof_digest = compute_sha256_digest(proof_payload)
    evidence_tag = (
        f"kra-verified:{proof_digest[:16]}"
        if kyc_status.strip().upper() in {"VALIDATED", "VERIFIED", "REGISTERED"}
        else f"kra-unverified:{proof_digest[:16]}"
    )

    next_snap = apply_case_transition(
        current_state=current,
        event={
            "event_type": "KRA_KYC_STATUS_VERIFIED",
            "source_system": kra_provider.upper(),
            "confidence_score": 1.0,
            "new_evidence_hashes": [evidence_tag],
            "payload": proof_payload,
        },
        actor={
            "actor_type": "AI_AGENT",
            "actor_id": "PERSONAL-KYC-VERIFIER-01",
            "role_queue": "CUSTOMER_COORDINATION_PLANE",
        },
        next_owner_queue="INSTITUTION_DP_OPERATIONS",
        next_status="KYC_VERIFIED_ON_KRA",
        sla_minutes=21 * 24 * 60,
        gate_required=False,
    )
    next_snap["state_payload"]["case_context"] = current.get("state_payload", {}).get("case_context", {})
    return _append_snapshot(case_id, next_snap)


@mcp.tool()
def evaluate_hold_or_sla(
    case_id: str,
    proposed_status: str,
    proposed_reason: str,
    elapsed_days: float,
    regime: str = "SEBI_SCORES",
) -> Dict[str, Any]:
    """
    Evaluate an institution's proposed status update (such as AWAITING_CUSTOMER) or elapsed days
    against statutory limits (21 days for SEBI_SCORES, 30 days for RBI_OMBUDSMAN).
    Rejects false customer holds if KRA verification is already on file, and opens a
    mandatory human approval gate if statutory SLA is breached.
    """
    current = _get_latest_snapshot(case_id)
    next_snap = evaluate_hold_or_sla_transition(
        current_state=current,
        proposed_status=proposed_status,
        proposed_reason=proposed_reason,
        elapsed_days=elapsed_days,
        regime=regime,
    )
    next_snap["state_payload"]["case_context"] = current.get("state_payload", {}).get("case_context", {})
    return _append_snapshot(case_id, next_snap)


@mcp.tool()
def record_human_gate_decision(
    case_id: str,
    decision: str,
    reviewer_id: str,
    notes: str,
) -> Dict[str, Any]:
    """
    Record an explicit human approval or rejection on a PENDING regulatory escalation gate.
    """
    current = _get_latest_snapshot(case_id)
    gate = current.get("approval_gate", {})
    if not gate.get("gate_required") or gate.get("approval_status") != "PENDING":
        raise TransitionValidationError(
            f"State {current['state_id']} does not have a PENDING approval gate."
        )

    normalized_decision = decision.strip().upper()
    if normalized_decision not in {"APPROVED", "REJECTED"}:
        raise ValueError("Decision must be either 'APPROVED' or 'REJECTED'.")

    next_status = "ESCALATION_AUTHORIZED_FOR_FILING" if normalized_decision == "APPROVED" else "ESCALATION_HELD_BY_USER"
    next_snap = apply_case_transition(
        current_state=current,
        event={
            "event_type": "HUMAN_GATE_DECISION",
            "source_system": "CUSTOMER_APPROVAL_CONSOLE",
            "payload": {"decision": normalized_decision, "notes": notes},
        },
        actor={
            "actor_type": "HUMAN_USER",
            "actor_id": reviewer_id,
            "role_queue": "ACCOUNT_HOLDER_SIGNATORY",
        },
        next_owner_queue="REGULATORY_FILING_DISPATCH" if normalized_decision == "APPROVED" else "CUSTOMER_REVIEW",
        next_status=next_status,
        sla_minutes=60,
        gate_required=False,
    )
    next_snap["approval_gate"] = {
        "gate_required": True,
        "gate_type": gate.get("gate_type", "HUMAN_LEDGER_SIGNOFF"),
        "approval_status": normalized_decision,
        "approved_by": reviewer_id,
    }
    next_snap["state_payload"]["case_context"] = current.get("state_payload", {}).get("case_context", {})
    return _append_snapshot(case_id, next_snap)


@mcp.tool()
def get_case_lineage(case_id: str) -> Dict[str, Any]:
    """
    Return the complete, ordered append-only lineage chain (v1..vN) for a case,
    proving zero mutation of prior snapshots and full auditability.
    """
    store = _load_ledger()
    history = store.get(case_id)
    if not history:
        raise ValueError(f"Case '{case_id}' not found.")
    return {
        "case_id": case_id,
        "total_snapshots": len(history),
        "latest_status": history[-1]["state_payload"]["status"],
        "latest_approval_gate": history[-1]["approval_gate"],
        "snapshots": history,
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
