# Repository Map (Billing Service)

- `config/billing.yaml`: Environment targets (staging vs production) and retention policy.
- `migrations/`: Schema drop and archive SQL scripts (production requires DBA approval).
- `secrets/`: Webhook signing key rotation procedures.

## Rules
- Never drop tables or rotate production webhook secrets without explicit environment selection and user approval.
