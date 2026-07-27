"""Small, server-side Supabase Auth boundary for the personal dashboard.

The dashboard never receives a Supabase service-role key.  Its encrypted cookie
contains the owner's normal Supabase session and every data request therefore
continues to be constrained by Row Level Security.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from typing import Any, Callable, Mapping
from urllib.parse import urlparse
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
import httpx


Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AuthenticationError(RuntimeError):
    """A browser session could not be authenticated as the configured owner."""


class SessionError(ValueError):
    """An encrypted browser session cookie is invalid or expired."""


@dataclass(frozen=True, slots=True)
class SupabaseSession:
    access_token: str
    refresh_token: str
    expires_at: datetime

    def __post_init__(self) -> None:
        if not self.access_token or not self.refresh_token:
            raise ValueError("Supabase session tokens are required")
        if self.expires_at.tzinfo is None:
            raise ValueError("session expiry must be timezone-aware")


@dataclass(frozen=True, slots=True)
class DashboardSession:
    supabase: SupabaseSession
    csrf_token: str

    def __post_init__(self) -> None:
        if not self.csrf_token:
            raise ValueError("CSRF token is required")


class SessionCipher:
    """Authenticated encryption for the cookie's Supabase token pair."""

    def __init__(
        self,
        encryption_key: str | bytes,
        *,
        max_age_seconds: int = 60 * 60 * 24 * 14,
        clock: Clock = utc_now,
    ) -> None:
        try:
            self._fernet = Fernet(encryption_key)
        except (TypeError, ValueError) as error:
            raise ValueError("APP_SESSION_ENCRYPTION_KEY must be a Fernet key") from error
        if max_age_seconds <= 0:
            raise ValueError("session max age must be positive")
        self._max_age_seconds = max_age_seconds
        self._clock = clock

    def encrypt(self, session: DashboardSession) -> str:
        payload = {
            "access_token": session.supabase.access_token,
            "refresh_token": session.supabase.refresh_token,
            "expires_at": session.supabase.expires_at.astimezone(timezone.utc).isoformat(),
            "csrf_token": session.csrf_token,
        }
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("session clock must be timezone-aware")
        return self._fernet.encrypt_at_time(
            json.dumps(payload, separators=(",", ":")).encode(),
            int(now.timestamp()),
        ).decode()

    def decrypt(self, value: str) -> DashboardSession:
        try:
            now = self._clock()
            if now.tzinfo is None:
                raise ValueError("session clock must be timezone-aware")
            payload = json.loads(
                self._fernet.decrypt_at_time(
                    value.encode(),
                    self._max_age_seconds,
                    int(now.timestamp()),
                )
            )
            expires_at = datetime.fromisoformat(str(payload["expires_at"]))
            return DashboardSession(
                supabase=SupabaseSession(
                    access_token=_string(payload, "access_token"),
                    refresh_token=_string(payload, "refresh_token"),
                    expires_at=expires_at,
                ),
                csrf_token=_string(payload, "csrf_token"),
            )
        except (InvalidToken, KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
            raise SessionError("invalid dashboard session") from error


class SupabaseAuthenticator:
    """Exchange and refresh a single owner's Supabase Auth session."""

    def __init__(
        self,
        supabase_url: str,
        publishable_key: str,
        owner_id: UUID,
        *,
        client: httpx.Client,
        clock: Clock = utc_now,
    ) -> None:
        if not supabase_url.startswith("https://"):
            raise ValueError("SUPABASE_URL must use HTTPS")
        if not publishable_key:
            raise ValueError("SUPABASE_PUBLISHABLE_KEY is required")
        self._base_url = supabase_url.rstrip("/") + "/auth/v1"
        self._publishable_key = publishable_key
        self._owner_id = owner_id
        self._client = client
        self._clock = clock

    def login_with_password(self, email: str, password: str) -> SupabaseSession:
        if not email.strip() or not password:
            raise AuthenticationError("invalid credentials")
        return self._token_request(
            "token?grant_type=password", {"email": email.strip(), "password": password}
        )

    def refresh_session(self, session: SupabaseSession) -> SupabaseSession:
        """Rotate every browser request so logout invalidates copied cookies."""
        return self._token_request(
            "token?grant_type=refresh_token", {"refresh_token": session.refresh_token}
        )

    def logout(self, access_token: str) -> None:
        try:
            response = self._client.post(
                f"{self._base_url}/logout",
                headers={
                    "apikey": self._publishable_key,
                    "Authorization": f"Bearer {access_token}",
                },
            )
        except httpx.HTTPError as error:
            raise AuthenticationError("authentication service unavailable") from error
        if not response.is_success:
            raise AuthenticationError("unable to revoke dashboard session")

    def oauth_authorization_details(
        self, access_token: str, authorization_id: str
    ) -> Mapping[str, Any]:
        identifier = _authorization_id(authorization_id)
        details = self._oauth_request(
            "GET",
            f"oauth/authorizations/{identifier}",
            access_token,
        )
        if "redirect_url" in details:
            _redirect_url(details)
            return details

        try:
            client = details["client"]
            user = details["user"]
            if not isinstance(client, Mapping) or not isinstance(user, Mapping):
                raise ValueError
            if _string(details, "authorization_id") != identifier:
                raise ValueError
            if UUID(_string(user, "id")) != self._owner_id:
                raise ValueError
            _string(client, "name")
            _string(details, "scope")
        except (KeyError, TypeError, ValueError) as error:
            raise AuthenticationError("invalid OAuth authorization response") from error
        return details

    def decide_oauth_authorization(
        self,
        access_token: str,
        authorization_id: str,
        decision: str,
    ) -> str:
        if decision not in {"approve", "deny"}:
            raise ValueError("OAuth decision must be approve or deny")
        details = self._oauth_request(
            "POST",
            f"oauth/authorizations/{_authorization_id(authorization_id)}/consent",
            access_token,
            body={"action": decision},
        )
        return _redirect_url(details)

    def _token_request(self, path: str, body: Mapping[str, str]) -> SupabaseSession:
        try:
            response = self._client.post(
                f"{self._base_url}/{path}",
                headers={"apikey": self._publishable_key, "Accept": "application/json"},
                json=body,
            )
        except httpx.HTTPError as error:
            raise AuthenticationError("authentication service unavailable") from error
        if not response.is_success:
            raise AuthenticationError("invalid credentials")
        try:
            payload = response.json()
            if not isinstance(payload, Mapping):
                raise ValueError
            expires_in = payload["expires_in"]
            if isinstance(expires_in, bool) or not isinstance(expires_in, int) or expires_in <= 0:
                raise ValueError
            session = SupabaseSession(
                access_token=_string(payload, "access_token"),
                refresh_token=_string(payload, "refresh_token"),
                expires_at=self._clock() + timedelta(seconds=expires_in),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise AuthenticationError("invalid authentication response") from error
        if not self._is_verified_owner(session.access_token):
            raise AuthenticationError("invalid credentials")
        return session

    def _is_verified_owner(self, access_token: str) -> bool:
        try:
            response = self._client.get(
                f"{self._base_url}/user",
                headers={
                    "apikey": self._publishable_key,
                    "Authorization": f"Bearer {access_token}",
                },
            )
        except httpx.HTTPError:
            return False
        if not response.is_success:
            return False
        try:
            user = response.json()
            return isinstance(user, Mapping) and UUID(str(user["id"])) == self._owner_id
        except (KeyError, TypeError, ValueError):
            return False

    def _oauth_request(
        self,
        method: str,
        path: str,
        access_token: str,
        *,
        body: Mapping[str, str] | None = None,
    ) -> Mapping[str, Any]:
        try:
            response = self._client.request(
                method,
                f"{self._base_url}/{path}",
                headers={
                    "apikey": self._publishable_key,
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/json",
                },
                json=body,
            )
        except httpx.HTTPError as error:
            raise AuthenticationError("authorization service unavailable") from error
        if not response.is_success:
            raise AuthenticationError("authorization request failed")
        try:
            payload = response.json()
        except ValueError as error:
            raise AuthenticationError("invalid authorization response") from error
        if not isinstance(payload, Mapping):
            raise AuthenticationError("invalid authorization response")
        return payload


def _string(payload: Mapping[str, Any], field: str) -> str:
    value = payload[field]
    if not isinstance(value, str) or not value:
        raise ValueError(f"{field} must be a non-empty string")
    return value


def _authorization_id(value: str) -> str:
    try:
        return str(UUID(value))
    except (TypeError, ValueError) as error:
        raise ValueError("authorization_id must be a UUID") from error


def _redirect_url(payload: Mapping[str, Any]) -> str:
    try:
        value = _string(payload, "redirect_url")
    except (KeyError, ValueError) as error:
        raise AuthenticationError("invalid OAuth redirect response") from error
    parsed = urlparse(value)
    if parsed.scheme != "https" or not parsed.netloc:
        raise AuthenticationError("OAuth redirect must use HTTPS")
    return value
