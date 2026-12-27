"""
MCP tool handlers for Twiggy Genie.

Each tool handler:
1. Validates inputs against strict schemas
2. Authenticates and authorizes the user
3. Calls existing backend service functions
4. Returns structured responses
5. Never duplicates business logic

Security:
- User identity comes from verified authentication, never from tool arguments
- All database queries filtered by authenticated user_id
- Policy Kernel enforces all business rules
- No auto-approval possible
"""

from . import (
    search_restaurants,
    get_menu,
    add_to_cart,
    view_cart,
    preview_order,
    place_order,
    track_order,
    cancel_order,
)

__all__ = [
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
]
