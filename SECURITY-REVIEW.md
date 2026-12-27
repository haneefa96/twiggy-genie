# Security Review Summary

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | docs/postgresql_rls_policies.sql | 9-38 | Live PostgreSQL inspection found RLS enabled on public tables but zero public policies and a role with BYPASSRLS. Database-level tenant isolation is unresolved. | 10/10 |
| 2 | 🟡 MEDIUM | backend/rate_limiter.py | 1-24 | Rate limiting is process-local and not shared across workers. | 9/10 |
| 3 | 🟡 MEDIUM | scripts/evaluate_genie.py | 50-96 | Evaluation no longer used missing previews as no-allergen success; real PostgreSQL/real-model results remain unexecuted. | 8/10 |
| 4 | 🟡 MEDIUM | backend/policies/kernel.py | 359-367 | Concurrent idempotency requests required database uniqueness; model and migration now propose the constraint but it is unapplied. | 9/10 |

## Implemented protections

- Application-level ownership checks for users, carts, orders, previews and MCP
  operations.
- Hashed, expiring and revocable API tokens.
- Server-side allergen, diet/Jain, closed-restaurant and high-value approval
  enforcement.
- User-bound, expiring, single-use confirmation previews.
- Explicit confirmation is required before placement.
- Prompt-injection data is treated as untrusted and excluded from model-visible
  restaurant descriptions.

## Live database facts

Read-only inspection used the configured PostgreSQL database. It found RLS
enabled on 17 public tables, zero public RLS policies and a connected role with
`BYPASSRLS`.

No RLS policy, role, privilege or migration was applied. The repository migration
head and live migration status remain separate, and new memory/group migrations
were not applied.
