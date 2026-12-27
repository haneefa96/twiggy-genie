# Twiggy Genie — System Architecture

## 1. Overview

Twiggy Genie is an AI-powered food-ordering application built around a React frontend, FastAPI backend, PostgreSQL database, and AI orchestration layer.

It supports two interaction approaches:

1. Traditional frontend-based food ordering.
2. Conversational ordering through the Genie assistant and compatible external AI clients using MCP.

The backend remains responsible for authentication, data access, business rules, and order execution.

## 2. System Architecture Diagram

```mermaid
flowchart TB
    U[User / Customer]

    subgraph Clients
        FE[React + Vite Frontend]
        EXT[External AI Clients]
    end

    subgraph Backend
        API[FastAPI Backend]
        AUTH[Authentication and Authorization]
        COM[Commerce Services]
        KERNEL[Policy Kernel]
        GENIE[LangGraph Genie Agent]
        MCP[MCP Server]
        TOOLS[MCP Tool Handlers]
    end

    subgraph Database
        DB[(PostgreSQL / Supabase)]
    end

    subgraph ExternalServices
        GEMINI[Google Gemini]
        SARVAM[Sarvam AI]
        WEATHER[Open-Meteo]
    end

    U --> FE
    U --> EXT

    FE --> API
    EXT --> MCP

    API --> AUTH
    API --> COM
    API --> GENIE

    GENIE --> GEMINI
    GENIE --> KERNEL
    GENIE --> TOOLS

    MCP --> TOOLS
    TOOLS --> COM

    COM --> KERNEL
    COM --> DB
    AUTH --> DB

    API --> SARVAM
    API --> WEATHER
```

The diagram represents the logical architecture. Exact runtime connections and deployment boundaries should be checked against the deployed configuration.

## 3. Technology Stack

| Component | Technology | Responsibility |
|---|---|---|
| Frontend | React | User interface |
| Frontend tooling | Vite | Development and build |
| Backend | FastAPI | REST API and application services |
| ORM | SQLAlchemy | Database access |
| Database | PostgreSQL / Supabase | Persistent application data |
| Migrations | Alembic | Database schema versioning |
| AI orchestration | LangGraph | Assistant workflow |
| Language model | Google Gemini | Conversational reasoning |
| Tool protocol | MCP | External AI tool access |
| Voice | Sarvam AI | Speech integration |
| Weather | Open-Meteo | Weather information |

## 4. Main Backend Components

### API Layer

The FastAPI application exposes application functionality through HTTP endpoints.

Responsibilities:
- Authentication.
- Restaurant discovery.
- Menu retrieval.
- Cart management.
- Order management.
- Genie assistant interaction.
- Voice integration.
- Weather-related functionality.

### Authentication and Authorization

Authentication establishes the identity of the current user.

Authorization ensures that protected resources and operations are accessible only to permitted users.

User-owned resources must be scoped to the authenticated identity.

### Commerce Services

Commerce services implement the core food-ordering operations:

- Restaurant and menu retrieval.
- Cart operations.
- Order preview.
- Order placement.
- Order tracking.
- Order cancellation.

### Policy Kernel

The Policy Kernel is the deterministic business-rule enforcement layer.

It is responsible for enforcing applicable restrictions before sensitive operations are completed.

AI-generated suggestions do not override deterministic application policies.

### Genie Agent

The Genie assistant uses LangGraph to coordinate conversational interactions and tool usage.

Gemini provides the language-model capability.

The assistant can use supported tools to retrieve information and perform permitted actions through backend services.

### MCP Server

The MCP server exposes food-ordering capabilities to compatible external AI clients.

The required MCP tools are:

| Tool | Responsibility |
|---|---|
| `search_restaurants` | Search available restaurants |
| `get_menu` | Retrieve restaurant menu |
| `add_to_cart` | Add items to a cart |
| `view_cart` | Retrieve cart contents |
| `preview_order` | Preview an order |
| `place_order` | Place an approved order |
| `track_order` | Retrieve order tracking information |
| `cancel_order` | Cancel an eligible order |

These tool names are part of the required interface and must remain unchanged.

## 5. Data Model

The following is a conceptual representation of the main application entities. Confirm exact table names, columns, and foreign-key relationships against `backend/database/models.py` and the current database migrations.

```mermaid
erDiagram
    USERS ||--o{ CARTS : owns
    USERS ||--o{ ORDERS : places
    USERS ||--o{ PROFILES : has

    RESTAURANTS ||--o{ DISHES : offers
    RESTAURANTS ||--o{ CARTS : associated_with

    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : selected_as

    ORDERS ||--o{ ORDER_AUDITS : records

    USERS {
        string id
    }

    PROFILES {
        string id
        string user_id
    }

    RESTAURANTS {
        integer id
        string name
    }

    DISHES {
        integer id
        integer restaurant_id
        string name
    }

    CARTS {
        integer id
        string user_id
        integer restaurant_id
    }

    CART_ITEMS {
        integer id
        integer cart_id
        integer dish_id
        integer quantity
    }

    ORDERS {
        integer id
        string user_id
    }

    ORDER_AUDITS {
        integer id
        integer order_id
    }
```

The diagram illustrates the conceptual relationships, not a guaranteed exact SQL schema. Adjust types and relationships to match the actual models before treating it as a database specification.

### Main entities

- **Users:** Application identities.
- **Profiles:** Additional user-related information.
- **Restaurants:** Food establishments available for discovery.
- **Dishes:** Menu items associated with restaurants.
- **Carts:** User-associated shopping carts.
- **Cart Items:** Individual dishes and quantities in a cart.
- **Orders:** Records of submitted food orders.
- **Order Audits:** Records associated with order activity.

Other implemented entities, such as order previews, cart snapshots, API tokens, group orders, and preference memory, should be documented according to their actual models and migrations.

## 6. Main Request Flows

### Authentication

1. User submits login credentials through the frontend.
2. Frontend sends the request to the FastAPI authentication endpoint.
3. Backend validates credentials.
4. Backend returns the appropriate authentication response.
5. Frontend uses the authenticated session or token for protected operations.

### Restaurant Discovery

1. User requests restaurant discovery.
2. Frontend calls the backend.
3. Backend retrieves restaurant data from PostgreSQL.
4. Restaurant information is returned to the frontend.
5. User selects a restaurant.

### Menu Retrieval

1. User selects a restaurant.
2. Frontend requests its menu.
3. Backend retrieves the restaurant's dishes.
4. Menu data is returned and displayed.

### Cart Management

1. User selects a dish and quantity.
2. Frontend sends an add-to-cart request.
3. Backend validates the request and user identity.
4. Commerce service updates persistent cart data.
5. Frontend refreshes the cart and totals.

For deletion:

1. User selects the remove action.
2. Frontend sends the appropriate request.
3. Backend verifies cart ownership.
4. The selected cart item is removed.
5. Updated cart contents and totals are returned.

### Order Preview and Placement

1. User requests an order preview.
2. Backend retrieves the cart.
3. Application validates the order.
4. Policy Kernel evaluates applicable restrictions.
5. User reviews the preview.
6. User explicitly confirms the order.
7. Backend processes the approved placement request.
8. Order information is persisted.

The AI assistant cannot independently bypass the application's confirmation and policy requirements.

### Order Tracking

1. User requests order status.
2. Backend verifies access to the order.
3. Backend retrieves the current order information.
4. Status is returned to the frontend or assistant.

## 7. MCP Request Flow

1. An external AI client connects to the MCP server.
2. The client discovers available tools.
3. The client invokes one of the required tool names.
4. MCP server validates the request and authentication where required.
5. The relevant tool handler executes.
6. The handler calls the application service.
7. Business policies and ownership checks are enforced.
8. The result is returned to the MCP client.

MCP provides the tool interface; it does not replace backend authorization or business logic.

## 8. Security and Data Isolation

Security is enforced through multiple layers:

- Authentication for protected operations.
- Authorization and resource ownership checks.
- Input validation.
- Application-level business rules.
- Policy Kernel enforcement.
- Database access controls and RLS where correctly configured and enabled for the application connection.

RLS policies must not be considered effective merely because they exist in the database. The actual database role and connection configuration must be verified.

## 9. Architecture Trade-offs

### FastAPI

**Advantages**
- Python ecosystem integration.
- Typed request and response validation.
- Automatic API documentation.
- Suitable for asynchronous application services.

**Trade-off**
- Requires careful management of asynchronous database operations and application lifecycle.

### PostgreSQL and Supabase

**Advantages**
- Relational data integrity.
- Transaction support.
- Persistent application data.
- PostgreSQL security features.

**Trade-off**
- Connection configuration, migrations, and database permissions require careful management.

### LangGraph and Gemini

**Advantages**
- Structured conversational workflows.
- Tool orchestration.
- Flexible AI-provider integration.

**Trade-off**
- Model output is not deterministic.
- External provider availability, latency, and cost must be considered.

### MCP

**Advantages**
- Standardized tool discovery and invocation.
- Enables external AI clients to interact with application capabilities.

**Trade-off**
- Requires secure authentication, transport configuration, and careful tool authorization.

### Deterministic Policy Kernel

**Advantages**
- Keeps critical business rules independent of model-generated responses.
- Provides consistent validation.
- Prevents the AI assistant from being the final authority for sensitive operations.

**Trade-off**
- Business policies must be explicitly implemented and maintained.

## 10. Current Limitations and Future Improvements

Potential improvements include:

- Production-grade distributed rate limiting.
- Expanded monitoring and observability.
- More comprehensive end-to-end testing.
- Further database isolation verification.
- Improved deployment automation.
- Additional restaurant and menu recommendation capabilities.
- More comprehensive voice interaction.
- Load testing and performance optimization.

These are improvement areas, not claims that the features are already implemented.

## 11. Important Interface Compatibility

The following MCP tool names must remain unchanged:

- `search_restaurants`
- `get_menu`
- `add_to_cart`
- `view_cart`
- `preview_order`
- `place_order`
- `track_order`
- `cancel_order`

Existing required HTTP endpoints, methods, request schemas, and response contracts must also remain compatible.

Refer to the actual FastAPI route definitions and MCP server implementation for the authoritative interfaces.
