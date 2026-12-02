# Immutable Case Lineage (`immutable-case-lineage`)

**Process-Aware AI Coordination & Audit-Ready State Transitions for Regulated Financial Operations**

`immutable-case-lineage` is a standalone, customer-tenant deployable reference engine implementing **DataFrame-style immutable state transitions** ($State_{t+1} = \mathcal{F}(State_t, Event)$) for regulated account resolution, operational disputes, and compliance workflows.

Instead of mutating ticket or case records in place—which destroys temporal evidence and obscures SLA accountability—every event appends a versioned, cryptographically hashed snapshot to an append-only ledger while keeping core custodial or financial ledgers strictly isolated behind human sign-off gates.

---

## Core Architectural Principles

1. **Pure, Non-Mutating State Transitions (`State_t + Event -> State_{t+1}`):** Historical snapshots are never overwritten (`UPDATE` and `DELETE` are blocked on the ledger store). Every step records `case_id`, `step_sequence`, `state_id`, `parent_state_id`, `timestamp_utc`, and SHA-256 evidence digests.
2. **State-Bound SLA Clocks & DAG Branching:** Step-level queues carry explicit `sla_due_at` deadlines, pause cleanly during `AWAITING_CUSTOMER_EVIDENCE` states, support parallel child verification branches, and emit non-maskable breach snapshots on timeout.
3. **Strict Separation of Coordination & Execution:** The AI coordinator operates on a scoped, read-only orchestration plane; any ledger adjustment or policy exception emits a pending approval gate (`gate_required = true`, `approval_status = PENDING`) requiring authenticated human sign-off.
4. **Zero-Custody Customer-Tenant Deployment:** Designed to run inside the buyer's own Azure or Google Cloud environment against their existing database and identity provider (Entra ID / Google IAM) so regulated data never leaves their security perimeter.

---

## Repository Structure

```text
immutable-case-lineage/
├── README.md
├── SECURITY.md
├── docs/
│   ├── architecture.md
│   ├── failure-modes.md
│   └── cloud-deployment.md
├── schemas/
│   ├── case_state_snapshot.schema.json
│   └── case_event.schema.json
├── src/
│   ├── lineage_core/
│   │   ├── __init__.py
│   │   ├── models.py
│   │   ├── transition.py
│   │   ├── validator.py
│   │   └── sla_engine.py
│   ├── ledger/
│   │   ├── base.py
│   │   └── postgres_ledger.py
│   ├── governance/
│   │   ├── approval_gates.py
│   │   └── redaction.py
│   └── api/
│       └── main.py
├── sql/
│   ├── 001_create_case_ledger.sql
│   └── 002_audit_and_queue_views.sql
├── deploy/
│   ├── Dockerfile
│   └── terraform/
├── tests/
│   ├── test_transition.py
│   ├── test_sla_and_dag.py
│   └── test_failure_modes.py
└── .github/
    └── workflows/
        └── ci.yml
```

---

## Quickstart (Local Verification)

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux / macOS:
source .venv/bin/activate

pip install jsonschema pytest
pytest -v
```

---

## Author & Reference Paper
* **Author:** Rajen Babubhai Choudhari — Enterprise Data, BI & AI Governance Practitioner (Toronto, ON)
* **Companion Whitepaper:** *Immutable Case Lineage for Regulated Customer Resolution: Designing Process-Aware AI Coordination Agents with DataFrame-Style State Transitions*
