# Roadmap

Each phase should produce a usable vertical slice and keep the previous phase
working.

## Phase 1 — MCP proof of concept ✅

Delivered:

- Python FastMCP server
- in-memory create/read/clear tools
- typed schemas and safety annotations
- unit tests
- Inspector verification
- temporary HTTPS tunnel
- successful ChatGPT web conversation

Exit condition: ChatGPT can log and retrieve fake entries end to end.

## Phase 2 — Durable personal tracker

Implemented in the repository:

- Supabase Postgres schema and migrations
- owner authentication and authorization
- one stored nutrition goal
- durable food entries
- create, read, update, and delete services
- `get_daily_status`
- server-rendered daily dashboard with quantity editing
- Docker Compose deployment on the Pop!_OS mini PC
- unit and HTTP-boundary tests across MCP, services, auth, dashboard, and the
  PostgREST repository

Remaining deployment acceptance:

- apply the additive Phase 2 migration
- create and lock down the one owner Auth account
- enable and verify Supabase OAuth 2.1 with explicit consent
- run real Postgres/RLS integration checks
- switch the mini PC to Supabase mode
- enable the stable Tailscale Funnel endpoint
- verify browser correction and restart durability end to end

Do not add external nutrition lookup yet. Accept explicit label values and store
their provenance.

Exit condition: authenticated entries and goals survive restarts, can be
corrected in a browser, and are privately usable through ordinary ChatGPT.

## Phase 3 — Attributable nutrition resolution

Build:

- common nutrition-source result
- manual-label source
- one FatSecret integration path
- Mercadona product-label resolution
- ambiguity and serving-size confirmation
- source links and retrieval timestamps in the dashboard

Exit condition: a named product can be resolved to an attributable serving and
logged without relying on model memory.

## Phase 4 — Operational hardening

Build:

- backups
- basic request/error logs without sensitive payloads
- deployment and rollback documentation

Exit condition: the personal tracker is safely reachable without keeping a Mac
and temporary tunnel running.

## Phase 5 — Productization, only if justified

Possible work:

- multiple users and per-user data isolation
- richer dashboard
- public plugin submission

This phase is not part of the personal MVP.
