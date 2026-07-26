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

Build:

- SQLite schema and migrations
- one stored nutrition goal
- durable food entries
- create, read, update, and delete services
- `get_daily_status`
- simple server-rendered daily dashboard
- integration tests across MCP, services, and SQLite

Do not add external nutrition lookup yet. Accept explicit label values and store
their provenance.

Exit condition: entries and goals survive restarts and can be reviewed in a
browser.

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

## Phase 4 — Private stable deployment

Build:

- stable HTTPS endpoint
- authentication or upstream access control
- backups
- basic request/error logs without sensitive payloads
- deployment and rollback documentation

Exit condition: the personal tracker is safely reachable without keeping a Mac
and temporary tunnel running.

## Phase 5 — Productization, only if justified

Possible work:

- multiple users and per-user data isolation
- OAuth
- PostgreSQL
- richer dashboard
- public plugin submission

This phase is not part of the personal MVP.
