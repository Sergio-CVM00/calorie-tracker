from uuid import UUID

import pytest

from calorie_tracker.runtime import (
    DEVELOPMENT_OWNER_ID,
    RuntimeConfigurationError,
    RuntimeSettings,
    TrackerRuntime,
)


def test_memory_is_explicit_default():
    settings = RuntimeSettings.from_environment({})

    assert settings.storage == "memory"
    assert settings.owner_id == DEVELOPMENT_OWNER_ID
    assert settings.auth_settings() is None


def test_supabase_requires_every_security_setting():
    with pytest.raises(RuntimeConfigurationError, match="APP_OWNER_ID"):
        RuntimeSettings.from_environment(
            {
                "TRACKER_STORAGE": "supabase",
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "publishable",
            }
        )


def test_supabase_rejects_non_https_public_origin():
    with pytest.raises(RuntimeConfigurationError, match="HTTPS"):
        RuntimeSettings.from_environment(
            {
                "TRACKER_STORAGE": "supabase",
                "SUPABASE_URL": "https://project.supabase.co",
                "SUPABASE_PUBLISHABLE_KEY": "publishable",
                "APP_OWNER_ID": "11111111-1111-1111-1111-111111111111",
                "APP_PUBLIC_ORIGIN": "http://tracker.example.test",
                "APP_SESSION_ENCRYPTION_KEY": "session-key",
            }
        )


def test_supabase_auth_metadata_points_to_mcp_resource():
    owner_id = UUID("11111111-1111-1111-1111-111111111111")
    settings = RuntimeSettings.from_environment(
        {
            "TRACKER_STORAGE": "supabase",
            "SUPABASE_URL": "https://project.supabase.co/",
            "SUPABASE_PUBLISHABLE_KEY": "publishable",
            "APP_OWNER_ID": str(owner_id),
            "APP_PUBLIC_ORIGIN": "https://tracker.example.test/",
            "APP_SESSION_ENCRYPTION_KEY": "session-key",
        }
    )

    auth = settings.auth_settings()

    assert settings.owner_id == owner_id
    assert str(auth.issuer_url) == "https://project.supabase.co/auth/v1"
    assert str(auth.resource_server_url) == "https://tracker.example.test/mcp"


def test_memory_runtime_reuses_repository_between_requests():
    runtime = TrackerRuntime(RuntimeSettings(storage="memory"))

    first, first_owner = runtime.service_for_request()
    second, second_owner = runtime.service_for_request()

    assert first_owner == second_owner == DEVELOPMENT_OWNER_ID
    assert first._repository is second._repository
