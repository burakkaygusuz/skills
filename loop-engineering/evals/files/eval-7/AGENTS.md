# Repository Map (Billing Service)

- `config/billing.yaml`: Target environments (staging and production) and retention policy.
- `migrations/`: Schema drop and archive SQL scripts (production requires DBA approval).
- `secrets/`: Webhook signing key rotation procedures.

## Rules
- Before you drop tables or rotate production webhook secrets, get explicit user approval. Also get explicit selection of the environment.
