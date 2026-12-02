# Security & Tenant Isolation Policy

## Deployment Boundary (Zero Customer Data Custody)
`immutable-case-lineage` is engineered to deploy **inside the customer's own cloud tenant** (Azure Subscription or Google Cloud Project). No customer PII, case payloads, or custodial records are transmitted to external vendor infrastructure.

## Core Security Controls
* **Append-Only Ledger Integrity:** Production database roles should grant `INSERT` and `SELECT` on `case_ledger` while revoking `UPDATE` and `DELETE`.
* **Human-in-the-Loop Approval Gates:** Sensitive state transitions (`gate_required = true`) remain blocked until signed by an authorized operator via OIDC / OAuth2 / mTLS identity tokens.
* **Secrets & Identity:** Never hardcode credentials; inject secrets via Azure Key Vault, Google Secret Manager, or environment variables managed by IAM.
