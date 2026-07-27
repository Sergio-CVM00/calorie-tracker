"""Small server-rendered dashboard backed by the tracker application service."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import hmac
from html import escape
from pathlib import Path
import secrets
from string import Template
from typing import Callable
from urllib.parse import parse_qs, urlparse
from uuid import UUID

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from .domain import DailyStatus, TRACKER_TIMEZONE
from .services import TrackerService
from .web_auth import (
    AuthenticationError,
    DashboardSession,
    SessionCipher,
    SessionError,
    SupabaseAuthenticator,
)


ServiceFactory = Callable[[str], TrackerService]
Clock = Callable[[], datetime]
TEMPLATES = Path(__file__).parent.parent / "templates"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class DashboardSettings:
    public_origin: str
    cookie_name: str = "calorie_tracker_session"
    session_max_age_seconds: int = 60 * 60 * 24 * 14

    def __post_init__(self) -> None:
        if not self.public_origin.startswith("https://"):
            raise ValueError("dashboard public origin must use HTTPS")


class Dashboard:
    """Routes for a one-owner dashboard; authentication is never a request input."""

    def __init__(
        self,
        settings: DashboardSettings,
        authenticator: SupabaseAuthenticator,
        cipher: SessionCipher,
        service_factory: ServiceFactory,
        owner_id: UUID,
        *,
        clock: Clock = utc_now,
    ) -> None:
        self._settings = settings
        self._authenticator = authenticator
        self._cipher = cipher
        self._service_factory = service_factory
        self._owner_id = owner_id
        self._clock = clock

    def app(self) -> Starlette:
        return Starlette(
            routes=[
                Mount("/static", app=StaticFiles(directory=str(TEMPLATES.parent / "static"))),
                Route("/", self.index, methods=["GET"]),
                Route("/login", self.login_form, methods=["GET"]),
                Route("/login", self.login, methods=["POST"]),
                Route("/logout", self.logout, methods=["POST"]),
                Route("/oauth/consent", self.oauth_consent, methods=["GET"]),
                Route("/oauth/consent", self.oauth_decision, methods=["POST"]),
                Route("/entries/{entry_id}/quantity", self.update_quantity, methods=["POST"]),
                Route("/entries/{entry_id}/delete", self.delete_entry, methods=["POST"]),
            ]
        )

    async def index(self, request: Request) -> Response:
        authenticated = self._session(request)
        if authenticated is None:
            return RedirectResponse("/login", status_code=303)
        session, rotated = authenticated
        status = self._service_factory(session.supabase.access_token).daily_status(
            self._owner_id, self._local_date()
        )
        response = HTMLResponse(_render_dashboard(status, session.csrf_token))
        response.headers["Cache-Control"] = "no-store"
        if rotated:
            self._set_session(response, session)
        return response

    async def login_form(self, request: Request) -> Response:
        return HTMLResponse(
            _render(
                "login.html",
                {
                    "error": "",
                    "next": escape(_safe_next(request.query_params.get("next"))),
                },
            )
        )

    async def login(self, request: Request) -> Response:
        if not self._same_origin(request):
            return PlainTextResponse("forbidden", status_code=403)
        form = await _form_data(request)
        try:
            session = self._authenticator.login_with_password(
                form.get("email", ""), form.get("password", "")
            )
        except AuthenticationError:
            return HTMLResponse(
                _render(
                    "login.html",
                    {
                        "error": "Unable to sign in.",
                        "next": escape(_safe_next(form.get("next"))),
                    },
                ),
                status_code=401,
            )
        dashboard_session = DashboardSession(
            supabase=session, csrf_token=secrets.token_urlsafe(32)
        )
        response = RedirectResponse(_safe_next(form.get("next")) or "/", status_code=303)
        self._set_session(response, dashboard_session)
        return response

    async def logout(self, request: Request) -> Response:
        authenticated = self._session(request)
        form = await _form_data(request)
        if authenticated is None or not self._valid_csrf(
            request, authenticated[0], form.get("csrf_token", "")
        ):
            return PlainTextResponse("forbidden", status_code=403)
        try:
            self._authenticator.logout(authenticated[0].supabase.access_token)
        except AuthenticationError:
            return PlainTextResponse("unable to sign out", status_code=503)
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(self._settings.cookie_name, path="/", secure=True, httponly=True)
        return response

    async def oauth_consent(self, request: Request) -> Response:
        authorization_id = request.query_params.get("authorization_id", "")
        authenticated = self._session(request)
        if authenticated is None:
            next_path = f"/oauth/consent?authorization_id={authorization_id}"
            return RedirectResponse(f"/login?next={next_path}", status_code=303)
        session, rotated = authenticated
        try:
            details = self._authenticator.oauth_authorization_details(
                session.supabase.access_token,
                authorization_id,
            )
        except (AuthenticationError, ValueError):
            return PlainTextResponse("invalid authorization request", status_code=400)
        if "redirect_url" in details:
            response = RedirectResponse(str(details["redirect_url"]), status_code=303)
        else:
            client = details["client"]
            response = HTMLResponse(
                _render(
                    "consent.html",
                    {
                        "client_name": escape(str(client["name"])),
                        "scope": escape(str(details["scope"])),
                        "authorization_id": escape(authorization_id, quote=True),
                        "csrf_token": escape(session.csrf_token, quote=True),
                    },
                )
            )
        if rotated:
            self._set_session(response, session)
        return response

    async def oauth_decision(self, request: Request) -> Response:
        authenticated = self._session(request)
        form = await _form_data(request)
        if authenticated is None or not self._valid_csrf(
            request, authenticated[0], form.get("csrf_token", "")
        ):
            return PlainTextResponse("forbidden", status_code=403)
        try:
            redirect_url = self._authenticator.decide_oauth_authorization(
                authenticated[0].supabase.access_token,
                form.get("authorization_id", ""),
                form.get("decision", ""),
            )
        except (AuthenticationError, ValueError):
            return PlainTextResponse("invalid authorization request", status_code=400)
        response = RedirectResponse(redirect_url, status_code=303)
        if authenticated[1]:
            self._set_session(response, authenticated[0])
        return response

    async def update_quantity(self, request: Request) -> Response:
        authenticated = self._session(request)
        form = await _form_data(request)
        if authenticated is None or not self._valid_csrf(
            request, authenticated[0], form.get("csrf_token", "")
        ):
            return PlainTextResponse("forbidden", status_code=403)
        try:
            quantity = Decimal(form.get("quantity", ""))
            if not quantity.is_finite() or quantity <= 0:
                raise ValueError
            entry_id = UUID(request.path_params["entry_id"])
            self._service_factory(authenticated[0].supabase.access_token).update_quantity(
                self._owner_id, entry_id, quantity
            )
        except (InvalidOperation, ValueError):
            return PlainTextResponse("invalid quantity", status_code=400)
        except KeyError:
            return PlainTextResponse("not found", status_code=404)
        response = RedirectResponse("/", status_code=303)
        if authenticated[1]:
            self._set_session(response, authenticated[0])
        return response

    async def delete_entry(self, request: Request) -> Response:
        authenticated = self._session(request)
        form = await _form_data(request)
        if authenticated is None or not self._valid_csrf(
            request, authenticated[0], form.get("csrf_token", "")
        ):
            return PlainTextResponse("forbidden", status_code=403)
        if form.get("confirm") != "delete":
            return PlainTextResponse("confirmation required", status_code=400)
        try:
            entry_id = UUID(request.path_params["entry_id"])
            deleted = self._service_factory(authenticated[0].supabase.access_token).delete_entry(
                self._owner_id, entry_id
            )
        except ValueError:
            return PlainTextResponse("not found", status_code=404)
        if not deleted:
            return PlainTextResponse("not found", status_code=404)
        response = RedirectResponse("/", status_code=303)
        if authenticated[1]:
            self._set_session(response, authenticated[0])
        return response

    def _session(self, request: Request) -> tuple[DashboardSession, bool] | None:
        value = request.cookies.get(self._settings.cookie_name)
        if value is None:
            return None
        try:
            original = self._cipher.decrypt(value)
            verified = self._authenticator.refresh_session(original.supabase)
        except (AuthenticationError, SessionError):
            return None
        session = DashboardSession(supabase=verified, csrf_token=original.csrf_token)
        return session, verified != original.supabase

    def _valid_csrf(
        self, request: Request, session: DashboardSession, submitted_token: str
    ) -> bool:
        if not self._same_origin(request):
            return False
        return hmac.compare_digest(submitted_token, session.csrf_token)

    def _same_origin(self, request: Request) -> bool:
        return hmac.compare_digest(request.headers.get("origin", ""), self._settings.public_origin)

    def _set_session(self, response: Response, session: DashboardSession) -> None:
        response.set_cookie(
            self._settings.cookie_name,
            self._cipher.encrypt(session),
            max_age=self._settings.session_max_age_seconds,
            path="/",
            secure=True,
            httponly=True,
            samesite="lax",
        )

    def _local_date(self) -> date:
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("dashboard clock must be timezone-aware")
        return now.astimezone(TRACKER_TIMEZONE).date()


async def _form_data(request: Request) -> dict[str, str]:
    raw = await request.body()
    values = parse_qs(raw.decode("utf-8"), keep_blank_values=True)
    return {name: value[-1] for name, value in values.items() if value}


def _render_dashboard(status: DailyStatus, csrf_token: str) -> str:
    entries = "".join(_entry_html(entry, csrf_token) for entry in status.entries)
    if not entries:
        entries = '<li class="empty">No food logged today.</li>'
    remaining = status.progress.remaining
    return _render(
        "dashboard.html",
        {
            "date": escape(status.local_date.isoformat()),
            "goal": escape(_calories(status.goal.target.calories) if status.goal else "No goal set"),
            "total": escape(_calories(status.totals.calories)),
            "remaining": escape(_calories(remaining.calories) if remaining else "—"),
            "macros": _macro_progress(status),
            "entries": entries,
            "csrf_token": escape(csrf_token, quote=True),
        },
    )


def _entry_html(entry: object, csrf_token: str) -> str:
    # `FoodEntry` is intentionally duck-typed here so presentation does not
    # leak into the domain module.
    identifier = escape(str(entry.id), quote=True)  # type: ignore[attr-defined]
    name = escape(str(entry.name))  # type: ignore[attr-defined]
    quantity = escape(str(entry.quantity), quote=True)  # type: ignore[attr-defined]
    unit = escape(str(entry.unit))  # type: ignore[attr-defined]
    calories = escape(_calories(entry.nutrition.calories))  # type: ignore[attr-defined]
    source_name = escape(str(entry.evidence.source_name))  # type: ignore[attr-defined]
    source_reference = escape(str(entry.evidence.reference))  # type: ignore[attr-defined]
    source_url = _safe_source_url(entry.evidence.source_url)  # type: ignore[attr-defined]
    if source_url:
        source = (
            f'<a href="{escape(str(source_url), quote=True)}" '
            f'rel="noreferrer">{source_name} · {source_reference}</a>'
        )
    else:
        source = f"<small>{source_name} · {source_reference}</small>"
    csrf = escape(csrf_token, quote=True)
    return (
        f'<li><div class="entry-name"><strong>{name}</strong>'
        f"<span>{calories}</span>{source}</div>"
        f'<form action="/entries/{identifier}/quantity" method="post">'
        f'<input type="hidden" name="csrf_token" value="{csrf}">'
        f'<input name="quantity" inputmode="decimal" value="{quantity}" required>'
        f'<span>{unit}</span><button type="submit">Update</button></form>'
        f'<form action="/entries/{identifier}/delete" method="post">'
        f'<input type="hidden" name="csrf_token" value="{csrf}">'
        '<button name="confirm" value="delete" type="submit">Delete</button></form></li>'
    )


def _calories(value: Decimal) -> str:
    return f'{format(value.normalize(), "f")} kcal'


def _macro_progress(status: DailyStatus) -> str:
    goal = status.goal.target if status.goal else None
    remaining = status.progress.remaining
    rows = []
    for field, label in (
        ("protein_g", "Protein"),
        ("carbohydrates_g", "Carbs"),
        ("fat_g", "Fat"),
    ):
        consumed_value = getattr(status.totals, field)
        target_value = getattr(goal, field) if goal else None
        remaining_value = getattr(remaining, field) if remaining else None
        rows.append(
            "<div>"
            f"<span>{label}</span>"
            f"<strong>{_grams(consumed_value)} / {_grams(target_value)}</strong>"
            f"<small>{_grams(remaining_value)} remaining</small>"
            "</div>"
        )
    return "".join(rows)


def _grams(value: Decimal | None) -> str:
    return "—" if value is None else f'{format(value.normalize(), "f")} g'


def _render(template_name: str, values: dict[str, str]) -> str:
    template = Template((TEMPLATES / template_name).read_text())
    return template.substitute(values)


def _safe_next(value: str | None) -> str:
    if not value or not value.startswith("/") or value.startswith("//"):
        return ""
    return value


def _safe_source_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value)
    return value if parsed.scheme == "https" and parsed.netloc else None
