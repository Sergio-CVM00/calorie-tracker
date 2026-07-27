from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from cryptography.fernet import Fernet
from starlette.testclient import TestClient

from calorie_tracker.dashboard import Dashboard, DashboardSettings
from calorie_tracker.domain import Basis, MacroValues, ManualLabelEvidence
from calorie_tracker.repositories import MemoryTrackerRepository
from calorie_tracker.services import TrackerService
from calorie_tracker.web_auth import DashboardSession, SessionCipher, SupabaseSession


OWNER = UUID("11111111-1111-1111-1111-111111111111")
NOW = datetime(2026, 7, 27, 10, tzinfo=timezone.utc)
ORIGIN = "https://tracker.example.test"


class FakeAuthenticator:
    def __init__(self, session: SupabaseSession) -> None:
        self.session = session

    def login_with_password(self, _: str, __: str) -> SupabaseSession:
        return self.session

    def refresh_session(self, _: SupabaseSession) -> SupabaseSession:
        return self.session

    def logout(self, access_token: str) -> None:
        assert access_token == "owner-access"

    def oauth_authorization_details(self, _: str, authorization_id: str):
        return {
            "authorization_id": authorization_id,
            "client": {"name": "ChatGPT"},
            "user": {"id": str(OWNER), "email": "me@example.test"},
            "scope": "openid",
        }

    def decide_oauth_authorization(
        self, _: str, __: str, decision: str
    ) -> str:
        assert decision in {"approve", "deny"}
        return f"https://chatgpt.com/callback?decision={decision}"


def build_client() -> tuple[TestClient, TrackerService, SessionCipher]:
    service = TrackerService(MemoryTrackerRepository(), clock=lambda: NOW)
    session = SupabaseSession("owner-access", "owner-refresh", NOW)
    cipher = SessionCipher(Fernet.generate_key())
    dashboard = Dashboard(
        DashboardSettings(ORIGIN),
        FakeAuthenticator(session),  # type: ignore[arg-type]
        cipher,
        lambda access_token: _service_for(access_token, service),
        OWNER,
        clock=lambda: NOW,
    )
    return TestClient(dashboard.app(), base_url=ORIGIN), service, cipher


def _service_for(access_token: str, service: TrackerService) -> TrackerService:
    assert access_token == "owner-access"
    return service


def _seed_entry(service: TrackerService):
    return service.create_manual_label_entry(
        OWNER,
        name="Bread",
        quantity=Decimal("150"),
        unit="g",
        basis=Basis(Decimal("100"), "g", MacroValues(Decimal("250"))),
        evidence=ManualLabelEvidence("Packet", NOW, "nutrition panel"),
        consumed_at=NOW,
    )


def _login(client: TestClient) -> str:
    response = client.post(
        "/login",
        data={"email": "me@example.test", "password": "secret"},
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )
    assert response.status_code == 303
    return response.headers["set-cookie"]


def test_dashboard_requires_a_session_and_serves_the_static_style():
    client, _, _ = build_client()

    response = client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert client.get("/static/dashboard.css").status_code == 200


def test_logout_revokes_session_and_clears_cookie():
    client, _, _ = build_client()
    _login(client)
    csrf = _csrf_from_page(client.get("/").text)

    response = client.post(
        "/logout",
        data={"csrf_token": csrf},
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert "calorie_tracker_session=" in response.headers["set-cookie"]
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_login_sets_an_encrypted_secure_http_only_cookie_and_renders_owner_data():
    client, service, _ = build_client()
    _seed_entry(service)

    set_cookie = _login(client)
    response = client.get("/")

    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert "SameSite=lax" in set_cookie
    assert "owner-access" not in set_cookie
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert "Bread" in response.text
    assert "375 kcal" in response.text


def test_quantity_edit_requires_same_origin_csrf_and_recalculates_via_service():
    client, service, _ = build_client()
    entry = _seed_entry(service)
    _login(client)
    page = client.get("/")
    csrf = _csrf_from_page(page.text)

    rejected = client.post(
        f"/entries/{entry.id}/quantity", data={"quantity": "200"}, headers={"Origin": ORIGIN}
    )
    cross_site = client.post(
        f"/entries/{entry.id}/quantity",
        data={"quantity": "200", "csrf_token": csrf},
        headers={"Origin": "https://evil.example"},
    )
    updated = client.post(
        f"/entries/{entry.id}/quantity",
        data={"quantity": "200", "csrf_token": csrf},
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )

    assert rejected.status_code == 403
    assert cross_site.status_code == 403
    assert updated.status_code == 303
    assert service.get_goal(OWNER) is None
    assert service.list_day(OWNER, NOW.date())[0].nutrition.calories == Decimal("500.000")


def test_delete_requires_explicit_button_confirmation():
    client, service, _ = build_client()
    entry = _seed_entry(service)
    _login(client)
    csrf = _csrf_from_page(client.get("/").text)

    rejected = client.post(
        f"/entries/{entry.id}/delete",
        data={"csrf_token": csrf}, headers={"Origin": ORIGIN},
    )
    deleted = client.post(
        f"/entries/{entry.id}/delete",
        data={"csrf_token": csrf, "confirm": "delete"}, headers={"Origin": ORIGIN},
        follow_redirects=False,
    )

    assert rejected.status_code == 400
    assert deleted.status_code == 303
    assert service.list_day(OWNER, NOW.date()) == []


def test_oauth_consent_requires_login_then_explicit_csrf_protected_decision():
    client, _, _ = build_client()
    authorization_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

    anonymous = client.get(
        f"/oauth/consent?authorization_id={authorization_id}",
        follow_redirects=False,
    )
    _login(client)
    consent = client.get(f"/oauth/consent?authorization_id={authorization_id}")
    csrf = _csrf_from_page(consent.text)
    rejected = client.post(
        "/oauth/consent",
        data={
            "authorization_id": authorization_id,
            "csrf_token": csrf,
            "decision": "approve",
        },
        headers={"Origin": "https://evil.example"},
    )
    approved = client.post(
        "/oauth/consent",
        data={
            "authorization_id": authorization_id,
            "csrf_token": csrf,
            "decision": "approve",
        },
        headers={"Origin": ORIGIN},
        follow_redirects=False,
    )

    assert anonymous.status_code == 303
    assert anonymous.headers["location"].startswith("/login?next=")
    assert consent.status_code == 200
    assert "Authorize ChatGPT?" in consent.text
    assert rejected.status_code == 403
    assert approved.status_code == 303
    assert approved.headers["location"] == (
        "https://chatgpt.com/callback?decision=approve"
    )


def _csrf_from_page(html: str) -> str:
    marker = 'name="csrf_token" value="'
    return html.split(marker, 1)[1].split('"', 1)[0]
