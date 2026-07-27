from datetime import datetime, timedelta, timezone
import json
from uuid import UUID

from cryptography.fernet import Fernet
import httpx
import pytest

from calorie_tracker.web_auth import (
    AuthenticationError,
    DashboardSession,
    SessionCipher,
    SessionError,
    SupabaseAuthenticator,
    SupabaseSession,
)


OWNER = UUID("11111111-1111-1111-1111-111111111111")
NOW = datetime(2026, 7, 27, 9, tzinfo=timezone.utc)


def test_cookie_payload_is_encrypted_and_round_trips():
    cipher = SessionCipher(Fernet.generate_key())
    session = DashboardSession(
        SupabaseSession("access-token", "refresh-token", NOW), "csrf-token"
    )

    encoded = cipher.encrypt(session)

    assert "access-token" not in encoded
    assert cipher.decrypt(encoded) == session
    with pytest.raises(SessionError):
        cipher.decrypt(encoded + "x")


def test_encrypted_cookie_has_a_hard_server_enforced_lifetime():
    current = {"now": NOW}
    cipher = SessionCipher(
        Fernet.generate_key(),
        max_age_seconds=60,
        clock=lambda: current["now"],
    )
    encoded = cipher.encrypt(
        DashboardSession(
            SupabaseSession("access-token", "refresh-token", NOW),
            "csrf-token",
        )
    )

    current["now"] = NOW + timedelta(seconds=61)

    with pytest.raises(SessionError):
        cipher.decrypt(encoded)


def test_password_login_verifies_the_configured_owner():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            assert request.url.query == b"grant_type=password"
            assert request.headers["apikey"] == "publishable"
            assert json.loads(request.content) == {"email": "me@example.test", "password": "secret"}
            return httpx.Response(
                200,
                json={"access_token": "access", "refresh_token": "refresh", "expires_in": 3600},
            )
        assert request.headers["authorization"] == "Bearer access"
        return httpx.Response(200, json={"id": str(OWNER)})

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co", "publishable", OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)), clock=lambda: NOW,
    )

    session = authenticator.login_with_password(" me@example.test ", "secret")

    assert session.access_token == "access"
    assert session.expires_at == datetime(2026, 7, 27, 10, tzinfo=timezone.utc)


def test_login_rejects_a_verified_non_owner():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/token"):
            return httpx.Response(
                200,
                json={"access_token": "access", "refresh_token": "refresh", "expires_in": 3600},
            )
        return httpx.Response(200, json={"id": "22222222-2222-2222-2222-222222222222"})

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co", "publishable", OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)), clock=lambda: NOW,
    )

    with pytest.raises(AuthenticationError):
        authenticator.login_with_password("me@example.test", "secret")


def test_every_dashboard_session_is_refreshed_then_reverified():
    calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.url.path.endswith("/user"):
            assert request.headers["authorization"] == "Bearer fresh"
            return httpx.Response(200, json={"id": str(OWNER)})
        assert request.url.query == b"grant_type=refresh_token"
        return httpx.Response(
            200,
            json={"access_token": "fresh", "refresh_token": "rotated", "expires_in": 3600},
        )

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co", "publishable", OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)), clock=lambda: NOW,
    )

    refreshed = authenticator.refresh_session(
        SupabaseSession("stale", "refresh", NOW)
    )

    assert refreshed.access_token == "fresh"
    assert refreshed.refresh_token == "rotated"
    assert [method for method, _ in calls] == ["POST", "GET"]


def test_logged_out_refresh_token_cannot_replay_a_copied_session():
    revoked = {"value": False}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/logout"):
            revoked["value"] = True
            return httpx.Response(204)
        if request.url.path.endswith("/token"):
            if revoked["value"]:
                return httpx.Response(401, json={"message": "refresh token revoked"})
            return httpx.Response(
                200,
                json={
                    "access_token": "fresh",
                    "refresh_token": "rotated",
                    "expires_in": 3600,
                },
            )
        return httpx.Response(200, json={"id": str(OWNER)})

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: NOW,
    )
    copied = SupabaseSession("copied-access", "copied-refresh", NOW)
    active = authenticator.refresh_session(copied)
    authenticator.logout(active.access_token)

    with pytest.raises(AuthenticationError):
        authenticator.refresh_session(copied)


def test_logout_revokes_the_supabase_session():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://project.supabase.co/auth/v1/logout"
        assert request.headers["authorization"] == "Bearer access"
        return httpx.Response(204)

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    assert authenticator.logout("access") is None


def test_oauth_consent_reads_owner_request_and_posts_explicit_decision():
    authorization_id = "h37yx5bxv2ywrxis5t6ejc3ouiwwzuqi"
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert request.headers["authorization"] == "Bearer access"
        if request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "authorization_id": authorization_id,
                    "redirect_uri": "https://chatgpt.com/callback",
                    "client": {
                        "id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
                        "name": "ChatGPT",
                        "uri": "https://chatgpt.com",
                        "logo_uri": "https://chatgpt.com/logo.png",
                    },
                    "scope": "openid",
                },
            )
        assert json.loads(request.content) == {"action": "approve"}
        return httpx.Response(
            200,
            json={"redirect_url": "https://chatgpt.com/callback?code=one"},
        )

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        clock=lambda: NOW,
    )

    details = authenticator.oauth_authorization_details("access", authorization_id)
    redirect = authenticator.decide_oauth_authorization(
        "access", authorization_id, "approve"
    )

    assert details["client"]["name"] == "ChatGPT"
    assert redirect == "https://chatgpt.com/callback?code=one"
    assert [request.method for request in requests] == ["GET", "POST"]


def test_oauth_consent_rejects_mismatched_details_and_unsafe_redirect():
    authorization_id = "h37yx5bxv2ywrxis5t6ejc3ouiwwzuqi"

    def mismatched(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "authorization_id": "anotherauthorizationrequestid",
                "client": {"name": "ChatGPT"},
                "scope": "openid",
            },
        )

    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(transport=httpx.MockTransport(mismatched)),
    )
    with pytest.raises(AuthenticationError):
        authenticator.oauth_authorization_details("access", authorization_id)

    def unsafe(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"redirect_url": "http://evil.example"})

    unsafe_authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(transport=httpx.MockTransport(unsafe)),
    )
    with pytest.raises(AuthenticationError):
        unsafe_authenticator.decide_oauth_authorization(
            "access", authorization_id, "deny"
        )


def test_oauth_consent_rejects_an_unsafe_authorization_identifier():
    authenticator = SupabaseAuthenticator(
        "https://project.supabase.co",
        "publishable",
        OWNER,
        client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(500)
            )
        ),
    )

    with pytest.raises(ValueError):
        authenticator.oauth_authorization_details("access", "../unsafe")
