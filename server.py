"""Minimal MCP server for a temporary, in-memory calorie diary."""

from datetime import datetime, timezone
import os
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.responses import JSONResponse


public_host = os.getenv("MCP_PUBLIC_HOST")
bind_host = os.getenv("MCP_BIND_HOST", "127.0.0.1")
allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
if public_host:
    allowed_hosts.append(public_host)

mcp = FastMCP(
    "Sergio Calories POC",
    host=bind_host,
    instructions=(
        "Use these tools only for Sergio's temporary calorie diary. "
        "Never invent calories: log_food requires a value supplied by Sergio. "
        "Only clear the log after an explicit request to delete every entry."
    ),
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=allowed_hosts,
        allowed_origins=[
            "http://127.0.0.1:*",
            "http://localhost:*",
            "http://[::1]:*",
            "https://chatgpt.com",
            "https://www.chatgpt.com",
        ],
    ),
)

# Deliberately temporary: restarting the server clears every entry.
entries: list[dict[str, Any]] = []


@mcp.custom_route("/health", methods=["GET"], include_in_schema=False)
async def health_check(_: Request) -> JSONResponse:
    """Report process health without exposing diary contents."""
    return JSONResponse({"status": "ok", "storage": "memory"})


def _total_calories() -> float:
    return sum(item["calories"] for item in entries)


@mcp.tool(
    title="Log food",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=False,
        idempotentHint=False,
        openWorldHint=False,
    ),
)
def log_food(name: str, calories: float) -> dict[str, Any]:
    """Log one food item in Sergio's temporary calorie diary.

    Use this only when Sergio explicitly asks to record food. Calories must be
    supplied by the user because this POC does not query a nutrition database.
    """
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
    title="Read food log",
    annotations=ToolAnnotations(
        readOnlyHint=True,
        destructiveHint=False,
        idempotentHint=True,
        openWorldHint=False,
    ),
)
def get_food_log() -> dict[str, Any]:
    """Return every entry in Sergio's temporary calorie diary."""
    return {
        "entries": entries.copy(),
        "total_calories": _total_calories(),
    }


@mcp.tool(
    title="Clear food log",
    annotations=ToolAnnotations(
        readOnlyHint=False,
        destructiveHint=True,
        idempotentHint=False,
        openWorldHint=False,
    ),
)
def clear_food_log(confirm: bool = False) -> dict[str, Any]:
    """Delete every entry in the temporary calorie diary.

    Use this only when Sergio explicitly requests clearing the complete log.
    Set confirm to true only after that explicit request.
    """
    if not confirm:
        return {"success": False, "error": "confirmation_required"}

    deleted_count = len(entries)
    entries.clear()
    return {"success": True, "deleted_count": deleted_count}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
