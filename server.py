"""Calorie Tracker MCP server and composition root."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from typing import Any
from urllib.parse import urlparse

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount

from calorie_tracker.dashboard import Dashboard, DashboardSettings
from calorie_tracker.mcp_interface import TrackerMcpInterface
from calorie_tracker.runtime import RuntimeSettings, TrackerRuntime
from calorie_tracker.web_auth import SessionCipher, SupabaseAuthenticator


settings = RuntimeSettings.from_environment()
runtime = TrackerRuntime(settings)

public_host = os.getenv("MCP_PUBLIC_HOST")
if settings.public_origin:
    public_host = urlparse(settings.public_origin).netloc
bind_host = os.getenv("MCP_BIND_HOST", "127.0.0.1")
allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
if public_host:
    allowed_hosts.append(public_host)

allowed_origins = [
    "http://127.0.0.1:*",
    "http://localhost:*",
    "http://[::1]:*",
    "https://chatgpt.com",
    "https://www.chatgpt.com",
]
if settings.public_origin:
    allowed_origins.append(settings.public_origin)

mcp = FastMCP(
    "Calorie Tracker",
    host=bind_host,
    instructions=(
        "Track the authenticated owner's daily calories and optional macros. "
        "Never invent nutrition values. Log food only from explicit label data "
        "with a human-readable source reference. Quantity corrections must use "
        "update_food_entry_quantity so stored basis facts remain unchanged. "
        "Never delete an entry unless the owner explicitly requested it."
    ),
    stateless_http=True,
    json_response=True,
    token_verifier=runtime.token_verifier,
    auth=settings.auth_settings(),
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=allowed_origins,
    ),
)

tool_meta = {
    "securitySchemes": [
        {"type": "oauth2", "scopes": []}
        if settings.is_persistent
        else {"type": "noauth"}
    ]
}


def _tracker() -> TrackerMcpInterface:
    service, owner_id = runtime.service_for_request()
    return TrackerMcpInterface(service, owner_id)


@mcp.custom_route("/health", methods=["GET"], include_in_schema=False)
async def health_check(_: Request) -> JSONResponse:
    """Report process health without exposing diary contents."""
    return JSONResponse({"status": "ok", "storage": settings.storage})


@mcp.tool(
    title="Set nutrition goal",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def set_nutrition_goal(
    calories: str,
    protein_g: str | None = None,
    carbohydrates_g: str | None = None,
    fat_g: str | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Set the owner's recurring daily nutrition goal.

    Calories are required. Macros and a short label are optional. Use only
    values the owner explicitly chose; this tool does not prescribe a diet.
    """
    return await _tracker().set_nutrition_goal(
        calories=calories,
        protein_g=protein_g,
        carbohydrates_g=carbohydrates_g,
        fat_g=fat_g,
        label=label,
    )


@mcp.tool(
    title="Get nutrition goal",
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def get_nutrition_goal() -> dict[str, Any] | None:
    """Return the owner's active recurring daily nutrition goal."""
    return await _tracker().get_nutrition_goal()


@mcp.tool(
    title="Log food from a label",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def log_manual_label_food(
    name: str,
    quantity: str,
    unit: str,
    basis_quantity: str,
    basis_unit: str,
    calories_per_basis: str,
    source_name: str,
    source_reference: str,
    protein_g_per_basis: str | None = None,
    carbohydrates_g_per_basis: str | None = None,
    fat_g_per_basis: str | None = None,
    source_url: str | None = None,
    consumed_at: str | None = None,
) -> dict[str, Any]:
    """Log one food using attributable nutrition-label facts.

    The logged unit must equal the label basis unit in this MVP. Do not call
    this tool with nutrition recalled by the model. `source_reference` should
    identify the exact label or owner-provided evidence.
    """
    return await _tracker().log_manual_label_food(
        name=name,
        quantity=quantity,
        unit=unit,
        basis_quantity=basis_quantity,
        basis_unit=basis_unit,
        calories_per_basis=calories_per_basis,
        protein_g_per_basis=protein_g_per_basis,
        carbohydrates_g_per_basis=carbohydrates_g_per_basis,
        fat_g_per_basis=fat_g_per_basis,
        source_name=source_name,
        source_reference=source_reference,
        source_url=source_url,
        consumed_at=consumed_at,
    )


@mcp.tool(
    title="Get daily nutrition status",
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def get_daily_status(local_date: str | None = None) -> dict[str, Any]:
    """Return one Madrid day's entries, totals, goal, and remaining nutrition."""
    return await _tracker().get_daily_status(local_date=local_date)


@mcp.tool(
    title="List food entries",
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def list_food_entries(
    local_date: str | None = None,
) -> list[dict[str, Any]]:
    """List one Madrid day's food entries in consumption order."""
    return await _tracker().list_food_entries(local_date=local_date)


@mcp.tool(
    title="Update food quantity",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def update_food_entry_quantity(
    entry_id: str, quantity: str
) -> dict[str, Any]:
    """Correct a food quantity and recalculate from its immutable label basis."""
    return await _tracker().update_food_entry_quantity(
        entry_id=entry_id,
        quantity=quantity,
    )


@mcp.tool(
    title="Delete food entry",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=False,
        openWorldHint=False,
    ),
    meta=tool_meta,
)
async def delete_food_entry(
    entry_id: str, confirm: bool = False
) -> dict[str, Any]:
    """Delete one food entry after the owner explicitly confirms the deletion."""
    if not confirm:
        return {
            "entry_id": entry_id,
            "deleted": False,
            "error": "confirmation_required",
        }
    return await _tracker().delete_food_entry(entry_id=entry_id)


# Phase 1 compatibility tools exist only in the explicitly selected memory
# runtime. They let the original POC tests and temporary connector keep working
# while the authenticated Supabase deployment is configured.
entries: list[dict[str, Any]] = []


def _total_calories() -> float:
    return sum(item["calories"] for item in entries)


if not settings.is_persistent:

    @mcp.tool(
        title="Log temporary food",
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=False,
            idempotentHint=False,
            openWorldHint=False,
        ),
        meta=tool_meta,
    )
    def log_food(name: str, calories: float) -> dict[str, Any]:
        """Log fake Phase 1 data; unavailable in the persistent deployment."""
        clean_name = name.strip()
        if not clean_name:
            return {"success": False, "error": "name_required"}
        if calories <= 0:
            return {"success": False, "error": "calories_must_be_positive"}
        entry = {
            "id": len(entries) + 1,
            "name": clean_name,
            "calories": calories,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        entries.append(entry)
        return {
            "success": True,
            "entry": entry,
            "daily_calories": _total_calories(),
        }

    @mcp.tool(
        title="Read temporary food log",
        annotations=ToolAnnotations(
            readOnlyHint=True,
            destructiveHint=False,
            idempotentHint=True,
            openWorldHint=False,
        ),
        meta=tool_meta,
    )
    def get_food_log() -> dict[str, Any]:
        """Return fake Phase 1 data; unavailable in persistent deployment."""
        return {"entries": entries.copy(), "total_calories": _total_calories()}

    @mcp.tool(
        title="Clear temporary food log",
        annotations=ToolAnnotations(
            readOnlyHint=False,
            destructiveHint=True,
            idempotentHint=False,
            openWorldHint=False,
        ),
        meta=tool_meta,
    )
    def clear_food_log(confirm: bool = False) -> dict[str, Any]:
        """Clear fake Phase 1 data only after an explicit owner request."""
        if not confirm:
            return {"success": False, "error": "confirmation_required"}
        deleted_count = len(entries)
        entries.clear()
        return {"success": True, "deleted_count": deleted_count}


dashboard: Dashboard | None = None
if settings.is_persistent:
    assert settings.supabase_url is not None
    assert settings.supabase_publishable_key is not None
    assert settings.public_origin is not None
    assert settings.session_encryption_key is not None
    dashboard = Dashboard(
        DashboardSettings(settings.public_origin),
        SupabaseAuthenticator(
            settings.supabase_url,
            settings.supabase_publishable_key,
            settings.owner_id,
            client=httpx.Client(timeout=10),
        ),
        SessionCipher(settings.session_encryption_key),
        runtime.service_for_verified_token,
        settings.owner_id,
    )
    # FastMCP currently exposes custom path routes but not a public mount API.
    # Keep this one composition-only use localized until the SDK adds one.
    mcp._custom_starlette_routes.append(Mount("/", app=dashboard.app()))


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
