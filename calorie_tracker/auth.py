"""Supabase-backed bearer-token verification for the MCP server."""

from __future__ import annotations

import base64
import binascii
import json
from typing import Any
from uuid import UUID

import httpx
from mcp.server.auth.provider import AccessToken, TokenVerifier


class SupabaseTokenVerifier(TokenVerifier):
    """Accept only a remotely verified Supabase session for one owner."""

    def __init__(
        self,
        supabase_url: str,
        publishable_key: str,
        owner_id: UUID,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._user_url = f"{supabase_url.rstrip('/')}/auth/v1/user"
        self._publishable_key = publishable_key
        self._owner_id = owner_id
        self._client = client or httpx.AsyncClient()

    async def verify_token(self, token: str) -> AccessToken | None:
        """Verify *token* with Supabase before reading any of its JWT claims."""
        try:
            response = await self._client.get(
                self._user_url,
                headers={
                    "apikey": self._publishable_key,
                    "Authorization": f"Bearer {token}",
                },
            )
        except httpx.HTTPError:
            return None

        if response.status_code != httpx.codes.OK:
            return None

        try:
            user = response.json()
            user_id = UUID(str(user["id"]))
        except (KeyError, TypeError, ValueError):
            return None

        if not isinstance(user, dict) or user_id != self._owner_id:
            return None

        claims = _decode_verified_jwt_claims(token)
        if claims is None or claims.get("sub") != str(self._owner_id):
            return None

        expires_at = claims.get("exp")
        if isinstance(expires_at, bool) or not isinstance(expires_at, int):
            return None

        return AccessToken(
            token=token,
            client_id="supabase",
            scopes=_scopes_from_claims(claims),
            expires_at=expires_at,
            subject=str(self._owner_id),
            claims=claims,
        )


def _decode_verified_jwt_claims(token: str) -> dict[str, Any] | None:
    """Decode claims only after Supabase has validated the token remotely."""
    parts = token.split(".")
    if len(parts) != 3:
        return None

    try:
        payload = parts[1] + "=" * (-len(parts[1]) % 4)
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (binascii.Error, ValueError, UnicodeDecodeError):
        return None

    return claims if isinstance(claims, dict) else None


def _scopes_from_claims(claims: dict[str, Any]) -> list[str]:
    scope = claims.get("scope")
    if isinstance(scope, str):
        return scope.split()

    scopes = claims.get("scopes")
    if isinstance(scopes, list) and all(isinstance(item, str) for item in scopes):
        return scopes

    return []
