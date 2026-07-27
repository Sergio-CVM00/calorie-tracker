import asyncio
import base64
import json
from uuid import UUID

import httpx

from calorie_tracker.auth import SupabaseTokenVerifier


OWNER_ID = UUID("11111111-1111-1111-1111-111111111111")


def _token(claims: dict[str, object]) -> str:
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).rstrip(b"=").decode()
    return f"header.{payload}.signature"


def _verify(
    status_code: int, body: object, token: str, owner_id: UUID = OWNER_ID
):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://project.supabase.co/auth/v1/user"
        assert request.headers["apikey"] == "publishable-key"
        assert request.headers["authorization"] == f"Bearer {token}"
        return httpx.Response(status_code, json=body)

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            verifier = SupabaseTokenVerifier(
                "https://project.supabase.co/",
                "publishable-key",
                owner_id,
                client,
            )
            return await verifier.verify_token(token)

    return asyncio.run(verify())


def test_accepts_remotely_verified_owner_token_and_exposes_verified_claims():
    token = _token({"sub": str(OWNER_ID), "exp": 2_000_000_000, "scope": "read write"})

    access_token = _verify(200, {"id": str(OWNER_ID)}, token)

    assert access_token is not None
    assert access_token.token == token
    assert access_token.client_id == "supabase"
    assert access_token.subject == str(OWNER_ID)
    assert access_token.expires_at == 2_000_000_000
    assert access_token.scopes == ["read", "write"]
    assert access_token.claims == {
        "sub": str(OWNER_ID),
        "exp": 2_000_000_000,
        "scope": "read write",
    }


def test_rejects_non_200_without_attempting_to_decode_the_token():
    assert _verify(401, {"message": "invalid JWT"}, "not-a-jwt") is None


def test_rejects_malformed_or_non_owner_responses():
    token = _token({"sub": str(OWNER_ID), "exp": 2_000_000_000})

    assert _verify(200, {}, token) is None
    assert _verify(200, {"id": "not-a-uuid"}, token) is None
    assert _verify(200, {"id": "22222222-2222-2222-2222-222222222222"}, token) is None


def test_rejects_a_token_with_claims_that_do_not_match_the_verified_owner():
    token = _token({"sub": "22222222-2222-2222-2222-222222222222", "exp": 2_000_000_000})

    assert _verify(200, {"id": str(OWNER_ID)}, token) is None
