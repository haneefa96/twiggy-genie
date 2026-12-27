# Twiggy Genie Deployment

## Architecture

- **API:** Render Docker web service running `backend.main:app`
- **MCP:** Separate Render Docker web service running `backend.mcp_server_v2.py` with Streamable HTTP
- **Database:** Existing Supabase PostgreSQL database
- **Frontend:** Vercel React/Vite application
- **Local MCP:** stdio transport remains available

Vercel is suitable for the frontend. It is not the preferred runtime for this MCP server because the MCP transport is a stateful HTTP process and its authentication and tool handlers depend on the existing database session. Render Docker services preserve that process model.

## Required Environment Variables

Set these in Render; never commit `.env` or paste credentials into source control.

### API service

| Variable | Required | Purpose |
|---|---:|---|
| `APP_ENV` | Yes | Set to `production` |
| `DATABASE_URL` | Yes | Existing Supabase PostgreSQL connection URL |
| `SECRET_KEY` | Yes | Random 32+ character application secret |
| `CORS_ORIGINS` | Yes | Exact Vercel origin, for example `https://app.example.vercel.app` |
| `ALLOWED_HOSTS` | Yes | Exact Render API hostname |
| `FORCE_HTTPS` | Yes | Set to `true` |
| `MAX_REQUEST_SIZE_BYTES` | No | Defaults to `1048576` |
| `LLM_PROVIDER` | Yes for Genie | Set to `gemini` or optional `openai` |
| `GEMINI_API_KEY` or `GOOGLE_API_KEY` | Yes for Gemini Genie | Backend-only Gemini key |
| `LLM_MODEL` | No | Defaults to `gemini-3.5-flash-lite` for Gemini |
| `LLM_API_KEY` or `OPENAI_API_KEY` | Yes only for OpenAI | Backend-only OpenAI key |
| `EVAL_DATABASE_URL` | No for deployment | Must point to an isolated approved evaluation database |
| `EVAL_DATABASE_APPROVED` | No for deployment | Set `true` only for explicit evaluation isolation |
| `SARVAM_API_KEY` | Yes for live voice | Backend-only Sarvam key |
| `REDIS_URL` | Recommended | Distributed rate limiting before horizontal scaling |
| `RLS_AUTH_ENABLED` | Yes for RLS rollout | Start with `false`; set `true` only after SQL approval |
| `RLS_DATABASE_URL` | Conditional | PostgreSQL URL for `twiggy_app` (`NOBYPASSRLS`); required when RLS is enabled |
| `RLS_TEST_DATABASE_URL` | No for production | Disposable PostgreSQL staging database used by rollback-only RLS integration tests |

For this controlled demo, keep `RLS_AUTH_ENABLED=false` and leave
`RLS_DATABASE_URL` unset. When `RLS_AUTH_ENABLED=true`, the application and authentication bootstrap both
use `RLS_DATABASE_URL`. The application will fail startup if this URL is
missing; it will not silently fall back to `DATABASE_URL` (which may still be
the `postgres` role). `BOOTSTRAP_DATABASE_URL` must be unset in RLS mode.
The RLS migration refuses to continue if `twiggy_app` owns any protected
table; PostgreSQL tests check table ownership and forced-RLS state.
Migration `f6a1c2d3e4b5` is additive and its downgrade intentionally fails
closed rather than disabling RLS or dropping policies. Stage and test it before
deployment; use a reviewed forward repair if rollback is needed.

### MCP service

| Variable | Required | Purpose |
|---|---:|---|
| `APP_ENV` | Yes | Set to `production` |
| `DATABASE_URL` | Yes | Existing Supabase PostgreSQL connection URL |
| `SECRET_KEY` | Yes | Random 32+ character application secret |
| `CORS_ORIGINS` | Yes | Exact allowed browser origins; no `*` in production |
| `ALLOWED_HOSTS` | Yes | Exact Render MCP hostname, without scheme or path |

Render's MCP service uses per-request bearer authentication, not `TWIGGY_API_TOKEN`.
Create a user API token through the API and send it in the MCP request's
`Authorization: Bearer` header. `TWIGGY_API_TOKEN` is only a local stdio fallback.

## Supabase and Migrations

Migrations run before the API deployment through `alembic upgrade head`. The Render blueprint does not reset or seed data. Supabase data is preserved.

Verify migration state before a production deployment:

```powershell
alembic current
alembic upgrade head
```

Do not use SQLite for the deployed application.

## Render Setup

1. Create a Render Blueprint from `render.yaml`.
2. Enter `DATABASE_URL` for both services.
3. Enter exact `CORS_ORIGINS` and `ALLOWED_HOSTS` values.
4. Keep each service's generated secret private; configure the existing Supabase URL for both services.
5. Deploy the API first and verify `/health` and `/health/ready`.
6. Deploy the MCP service and verify `/health`; its Streamable HTTP endpoint is `/mcp`.
7. Obtain a user-scoped API token from the authenticated API `POST /api/tokens` endpoint and send it as `Authorization: Bearer <token>` to protected MCP tools.

Manual setup requires Render account access and Supabase credential access.

## Vercel Setup

Vercel detects the existing Vite project; no `vercel.json` is required for the standard build.
Use the repository root as the project root, `npm run build` as the build command, and `dist` as the output directory.

Set the frontend environment variable:

```text
VITE_API_BASE_URL=https://<render-api-host>
```

Use the API origin only (do not append `/api`); frontend requests already include that path.
Add the exact Vercel origin to `CORS_ORIGINS` on the API service. Redeploy the API after changing CORS.
Never put backend credentials or API keys in a `VITE_*` variable.

## Health Checks

- API liveness: `https://<api-host>/health`
- API readiness/database: `https://<api-host>/health/ready`
- MCP process liveness: `https://<mcp-host>/health`
- MCP Streamable HTTP: `https://<mcp-host>/mcp`

## MCP Transports

- Local stdio: `python -m backend.mcp_server_v2`
- Remote Streamable HTTP: `python -m backend.mcp_server_v2 --port <port>`

The MCP service binds to all interfaces in production and validates the incoming Host and Origin using `ALLOWED_HOSTS` and `CORS_ORIGINS`. The MCP service must be tested with a real MCP client or MCP Inspector. HTTP health success alone is not external client or tool interoperability evidence.

## Known Limitations

- In-memory rate limiting is not shared across multiple workers; use Redis before horizontal scaling.
- RLS SQL is documented but is not automatically applied or verified on Supabase.
- Email verification and password reset are not implemented.
- The MCP HTTP SDK authentication path must be tested against the actual deployed transport.
- Dish model data has no image field, so a production dish image cannot be inferred without changing the real data model.

## Manual setup required

### Gemini/LLM

1. Create or use a Google AI Gemini API project.
2. Create a Gemini API key.
3. Edit the local `.env` file.
4. Set `LLM_PROVIDER=gemini`.
5. Set `GEMINI_API_KEY=<your-secret-key>` or `GOOGLE_API_KEY=<your-secret-key>`.
6. Set `LLM_MODEL=gemini-3.5-flash-lite` or an approved model available to the key.
6. Set an isolated `EVAL_DATABASE_URL` before running M6.
7. Run `python scripts/evaluate_genie.py --limit 25`.

Do not paste the key into chat or source control.

### Isolated evaluation PostgreSQL

1. Create a dedicated PostgreSQL database that contains no production or real
   payment data.
2. Set `EVAL_DATABASE_URL` in `.env`.
3. Run `python scripts/import_data.py` with that URL.
4. Run the evaluation script and keep the generated JSON/Markdown reports.

### Sarvam

1. Create an account at https://indus.sarvam.ai/key-management.
2. Create an API key.
3. Edit the local `.env` file.
4. Set `SARVAM_API_KEY=<your-secret-key>`.
5. Live TTS/STT verification is then available through `/api/voice/transcribe`
   and `/api/voice/synthesize`.

The key was live-tested in this workspace. Do not place it in `VITE_*` variables.
