# Twiggy Genie

**AI-Powered Food Ordering Platform**

Twiggy Genie is an AI-powered food ordering platform that allows users to discover restaurants, explore menus, manage shopping carts, place and track orders, and interact with an AI-powered conversational assistant.

The platform combines a traditional food-ordering experience with AI assistance and Model Context Protocol (MCP), allowing external AI clients to interact with supported food-ordering capabilities.

## Features

### Food Ordering
- Discover available restaurants.
- Browse restaurant menus and dishes.
- Add items to the shopping cart.
- View and manage cart items.
- Remove items from the cart.
- Preview orders before confirmation.
- Place and track orders.
- Cancel eligible orders.

### AI Genie Assistant
- Conversational food-ordering assistance.
- Restaurant and menu discovery through AI tools.
- LangGraph-based orchestration.
- Gemini integration.
- Policy-based validation before sensitive ordering actions.

### MCP Integration
Twiggy Genie exposes food-ordering capabilities through MCP.

The required MCP tool names are:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

### Additional Integrations
- Sarvam AI voice integration.
- Weather-based recommendations using Open-Meteo.
- PostgreSQL database through Supabase.
- Authentication and user-specific data isolation.

Feature availability depends on the current deployment and configuration.

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL, Supabase |
| ORM | SQLAlchemy |
| Database migrations | Alembic |
| AI orchestration | LangGraph |
| Language model | Google Gemini |
| AI tool integration | Model Context Protocol (MCP) |
| Voice | Sarvam AI |
| Weather | Open-Meteo |
| Testing | Pytest, frontend test framework |

## Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for the system architecture diagram, data model, request flow, and technology trade-offs.

## Project Structure

```text
twiggy_genie_v1/
├── backend/
│   ├── api/
│   │   └── v1/
│   │       └── endpoints/
│   ├── database/
│   ├── genie/
│   ├── policies/
│   ├── services/
│   ├── tool_handlers/
│   ├── main.py
│   ├── mcp_server.py
│   └── mcp_server_v2.py
├── migrations/
├── scripts/
├── src/
│   ├── App.jsx
│   ├── api.js
│   └── main.jsx
├── tests/
├── docs/
├── .env.example
├── ARCHITECTURE.md
├── Dockerfile
├── requirements.txt
├── package.json
└── README.md
```

## Prerequisites

- Python 3.11 or the version specified by the project configuration.
- Node.js and npm.
- PostgreSQL/Supabase database.
- Required API keys for integrations you want to enable.

## Local Setup

### 1. Clone the repository

```bash
git clone YOUR_PUBLIC_REPOSITORY_URL
cd twiggy-genie
```

### 2. Backend setup

Create and activate a Python virtual environment.

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

### 3. Configure environment variables

Create your local environment file:

```powershell
Copy-Item .env.example .env
```

Open `.env` and configure the required values.

Use `.env.example` as the authoritative list of environment variable names.

Never commit `.env` or share its secret values.

### 4. Start the backend

Use the application's configured FastAPI entry point:

```powershell
uvicorn backend.main:app --reload
```

API documentation, when the development server is running:

```text
http://127.0.0.1:8000/docs
```

### 5. Frontend setup

Install dependencies:

```powershell
npm install
```

Start the development server:

```powershell
npm run dev
```

Open the local URL displayed by Vite.

### 6. Database setup

Configure the PostgreSQL connection using the environment variables documented in `.env.example`.

Apply migrations only after reviewing the database configuration and confirming that the target database is correct.

```powershell
alembic upgrade head
```

Do not run migrations against a production database without a backup and explicit approval.

## Environment Variables

The `.env.example` file documents the environment variables required by the application.

Depending on enabled features, configuration may include:

- Database connection.
- Application secret key.
- Application environment.
- CORS and allowed-host configuration.
- Authentication and security settings.
- Gemini provider configuration.
- Sarvam AI configuration.
- Other integration settings.

Refer to `.env.example` for exact variable names and safe placeholder values.

## Test Logins

No shared production credentials are published in this repository.

Evaluators can use the registration flow to create their own account if registration is enabled.

If dedicated demo accounts are created and verified, add their test email addresses and instructions here. Never publish production passwords or personal credentials.

## Running Tests

### Backend

```powershell
pytest
```

### Frontend

```powershell
npm test
```

Use the exact test command configured in `package.json` if it differs.

### Production build

```powershell
npm run build
```

## Feature Status

| Feature | Status |
|---|---|
| Restaurant discovery | Implemented; verify against live backend |
| Menu browsing | Implemented; verify against live backend |
| User authentication | Implementation present; verify sign-in |
| Add to cart | Requires functional verification |
| Delete cart items | Requires functional verification |
| Cart persistence | Requires verification |
| Order preview | Implemented; verify workflow |
| Order placement | Implemented; verify workflow |
| Order tracking | Implemented; verify workflow |
| Order cancellation | Implemented; verify workflow |
| LangGraph orchestration | Implemented; verify configured provider |
| Gemini integration | Implemented; verify live credentials |
| MCP integration | Eight required tools implemented; verify deployed transport |
| Sarvam voice | Integration present; verify live credentials |
| Weather recommendations | Integration present; verify live service |

Update this table after running the corresponding tests. Do not mark features as fully verified based only on code inspection.

## AI Usage Log

### AI functionality

- **Google Gemini:** Language-model integration for conversational AI.
- **LangGraph:** Orchestration of the assistant's workflow.
- **MCP:** Exposes food-ordering tools to compatible AI clients.
- **Sarvam AI:** Voice-related integration.
- **Open-Meteo:** Weather information used for recommendations.

### Deterministic application logic

Important business operations are handled by application code rather than relying solely on AI-generated decisions.

These include:
- Authentication and authorization.
- Cart ownership.
- Order validation.
- Policy Kernel enforcement.
- Order preview and confirmation requirements.
- Database persistence.
- Order state management.

### AI-assisted development

AI coding assistants were used during development for implementation assistance, debugging, documentation, and testing support.

Human review and testing are required for all generated changes.

## Security

- Environment secrets are stored outside source control.
- Authentication protects user-specific functionality.
- User-owned resources must be checked for ownership.
- Sensitive order operations use application-level validation.
- The Policy Kernel provides deterministic policy enforcement.

Security claims and production readiness must be confirmed through actual testing and review.

## Deployment

Deployment configuration and instructions are maintained in [DEPLOYMENT.md](DEPLOYMENT.md).

Live application: **[Add verified deployed frontend URL]**

Backend API: **[Add verified deployed API URL]**

Only publish URLs that have been tested successfully.

## License

[Add the project's chosen license before publishing, if applicable.]
