"""Environment-driven composition for memory and Supabase tracker services."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Mapping
from uuid import UUID

import httpx
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from pydantic import AnyHttpUrl

from .auth import SupabaseTokenVerifier
from .repositories import MemoryTrackerRepository
from .services import TrackerService
from .supabase_repository import SupabaseTrackerRepository


DEVELOPMENT_OWNER_ID = UUID("00000000-0000-0000-0000-000000000001")


class RuntimeConfigurationError(RuntimeError):
    """The process environment cannot produce a safe runtime."""


@dataclass(frozen=True, slots=True)
class RuntimeSettings:
    storage: str
    supabase_url: str | None = None
    supabase_publishable_key: str | None = None
    owner_id: UUID = DEVELOPMENT_OWNER_ID
    public_origin: str | None = None
    session_encryption_key: str | None = None

    @classmethod
    def from_environment(
        cls, environment: Mapping[str, str] | None = None
    ) -> "RuntimeSettings":
        values = os.environ if environment is None else environment
        storage = values.get("TRACKER_STORAGE", "memory").strip().casefold()
        if storage == "memory":
            return cls(storage=storage)
        if storage != "supabase":
            raise RuntimeConfigurationError(
                "TRACKER_STORAGE must be either memory or supabase"
            )

        required = {
            "SUPABASE_URL": values.get("SUPABASE_URL", "").strip(),
            "SUPABASE_PUBLISHABLE_KEY": values.get(
                "SUPABASE_PUBLISHABLE_KEY", ""
            ).strip(),
            "APP_OWNER_ID": values.get("APP_OWNER_ID", "").strip(),
            "APP_PUBLIC_ORIGIN": values.get("APP_PUBLIC_ORIGIN", "").strip(),
            "APP_SESSION_ENCRYPTION_KEY": values.get(
                "APP_SESSION_ENCRYPTION_KEY", ""
            ).strip(),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeConfigurationError(
                "missing Supabase runtime settings: " + ", ".join(missing)
            )

        try:
            owner_id = UUID(required["APP_OWNER_ID"])
            public_origin = str(AnyHttpUrl(required["APP_PUBLIC_ORIGIN"])).rstrip("/")
            supabase_url = str(AnyHttpUrl(required["SUPABASE_URL"])).rstrip("/")
        except ValueError as error:
            raise RuntimeConfigurationError(
                "APP_OWNER_ID and public URLs must be valid"
            ) from error

        if not public_origin.startswith("https://"):
            raise RuntimeConfigurationError("APP_PUBLIC_ORIGIN must use HTTPS")
        if not supabase_url.startswith("https://"):
            raise RuntimeConfigurationError("SUPABASE_URL must use HTTPS")

        return cls(
            storage=storage,
            supabase_url=supabase_url,
            supabase_publishable_key=required["SUPABASE_PUBLISHABLE_KEY"],
            owner_id=owner_id,
            public_origin=public_origin,
            session_encryption_key=required["APP_SESSION_ENCRYPTION_KEY"],
        )

    @property
    def is_persistent(self) -> bool:
        return self.storage == "supabase"

    def auth_settings(self) -> AuthSettings | None:
        if not self.is_persistent:
            return None
        assert self.supabase_url is not None
        assert self.public_origin is not None
        return AuthSettings(
            issuer_url=AnyHttpUrl(f"{self.supabase_url}/auth/v1"),
            resource_server_url=AnyHttpUrl(f"{self.public_origin}/mcp"),
            required_scopes=[],
        )


class TrackerRuntime:
    """Create an owner-scoped service for each trusted MCP request."""

    def __init__(
        self,
        settings: RuntimeSettings,
        *,
        sync_client: httpx.Client | None = None,
        async_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings
        self._sync_client = sync_client or httpx.Client(timeout=10)
        self._memory_repository = (
            MemoryTrackerRepository() if not settings.is_persistent else None
        )
        self.token_verifier = None
        if settings.is_persistent:
            assert settings.supabase_url is not None
            assert settings.supabase_publishable_key is not None
            self.token_verifier = SupabaseTokenVerifier(
                settings.supabase_url,
                settings.supabase_publishable_key,
                settings.owner_id,
                client=async_client,
            )

    def service_for_request(self) -> tuple[TrackerService, UUID]:
        if not self.settings.is_persistent:
            assert self._memory_repository is not None
            return TrackerService(self._memory_repository), self.settings.owner_id

        token = get_access_token()
        if token is None or token.subject != str(self.settings.owner_id):
            raise PermissionError("an authenticated owner session is required")

        assert self.settings.supabase_url is not None
        assert self.settings.supabase_publishable_key is not None
        repository = SupabaseTrackerRepository(
            self.settings.supabase_url,
            self.settings.supabase_publishable_key,
            token.token,
            self._sync_client,
        )
        return TrackerService(repository), self.settings.owner_id

    def service_for_verified_token(self, access_token: str) -> TrackerService:
        """Build a durable service after the dashboard verified its owner session."""
        if not self.settings.is_persistent:
            raise RuntimeConfigurationError(
                "verified-token services require Supabase storage"
            )
        if not access_token:
            raise PermissionError("an authenticated owner session is required")
        assert self.settings.supabase_url is not None
        assert self.settings.supabase_publishable_key is not None
        return TrackerService(
            SupabaseTrackerRepository(
                self.settings.supabase_url,
                self.settings.supabase_publishable_key,
                access_token,
                self._sync_client,
            )
        )
