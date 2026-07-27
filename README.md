# Calorie Tracker

A small personal calorie and nutrition tracker operated through ordinary
ChatGPT conversations, powered by MCP.

The project began as a proof of concept to answer one question:

> Can ChatGPT discover a private MCP tool, call it from natural language,
> persist the result in a Python process, and use that result in a later turn?

Yes. On 26 July 2026, the complete flow was verified with ChatGPT web:

```text
ChatGPT
  -> public HTTPS MCP endpoint
  -> Python FastMCP server
  -> in-memory calorie log
  -> structured result
  -> ChatGPT response
```

The verified conversation logged a 350 kcal sandwich, added a 105 kcal banana,
and correctly returned a total of 455 kcal.

On 27 July 2026, the Docker deployment was also verified on the target Pop!_OS
mini PC. The container started successfully, reported healthy, and returned
HTTP 200 from its loopback-only `/health` endpoint.

The Supabase foundation is also live on the free plan. Phase 2 now includes the
owner-scoped domain and repository code, exact quantity recalculation, OAuth
token verification, a server-rendered dashboard, and an explicit OAuth consent
screen. The additive Phase 2 migration and production security settings still
need to be applied before switching the mini PC from memory mode.

## Current status

Phase 1 is complete:

- ChatGPT discovers the MCP server.
- ChatGPT selects tools from natural-language requests.
- Tools receive typed arguments and return structured results.
- Entries can be created, read, and cleared.
- Destructive and read-only actions advertise accurate MCP safety annotations.
- Unit tests and MCP Inspector validation pass.
- The hardened, loopback-only Docker Compose bundle runs successfully on the
  target mini PC.
- The initial Supabase schema is applied and versioned under
  `supabase/migrations/`.

The deployed mini-PC process still deliberately uses memory mode. Restarting
that process deletes its fake test log. The code fails closed when Supabase mode
is selected without a complete owner, HTTPS, and encrypted-session
configuration.

## Product direction

The intended personal product should let a user:

1. Save a daily calorie and macro goal.
2. Ask ChatGPT what they can eat given the remaining daily budget.
3. Create, read, update, and delete food-log entries through ChatGPT.
4. Review the same log through a simple web page without asking ChatGPT.
5. Resolve nutritional values from attributable sources such as FatSecret or a
   real product label, including Mercadona labels.

The MVP decisions are recorded in [the decision log](docs/DECISIONS.md).

## Keep the architecture small

The recommended MVP is one deployable Python application:

```text
ChatGPT MCP tools ─┐
                   ├─> application services -> Supabase Postgres
Simple web pages ──┘             |
                                 └-> nutrition-source adapters
```

The MCP interface and web interface share the same application services. They
do not implement calorie logic separately.

See:

- [Product brief](docs/PRODUCT.md)
- [Accepted decisions](docs/DECISIONS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Development guide](docs/DEVELOPMENT.md)
- [Mini PC deployment](docs/DEPLOYMENT.md)

## Run the proof of concept

Requirements:

- Python 3.11–3.14
- [`uv`](https://docs.astral.sh/uv/)

Install and test:

```bash
uv sync
uv run pytest
```

Run the local MCP server:

```bash
uv run python server.py
```

Its streamable HTTP endpoint is:

```text
http://localhost:8000/mcp
```

Validate it with MCP Inspector:

```bash
npx -y @modelcontextprotocol/inspector@latest
```

Choose `Streamable HTTP` and connect to `http://localhost:8000/mcp`.

## Run with Docker

The deployment bundle exposes the POC only on the host's loopback interface:

```bash
cp .env.example .env
docker compose up --build -d
curl http://127.0.0.1:8000/health
```

Do not enable the public Tailscale Funnel while the deployed process still uses
memory mode. Apply and verify the Phase 2 security checklist in the
[deployment guide](docs/DEPLOYMENT.md) first.

For the complete temporary-tunnel and ChatGPT developer-mode procedure, see the
[development guide](docs/DEVELOPMENT.md).

## Safety

Do not use the current POC for real health information:

- It has no authentication.
- A temporary tunnel URL effectively acts as its credential.
- The in-memory store is not durable.
- It accepts calories supplied by the user; it does not yet validate nutrition.
- This project is a tracking tool, not medical or dietary advice.

## License

[MIT](LICENSE)
