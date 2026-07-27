![Calories Tracker — personal nutrition, durable data, chat first](docs/assets/calories-tracker-header.png)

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

On 27 July 2026, the durable personal MVP was verified end to end:

```text
ChatGPT web
  -> OAuth-authenticated MCP over Tailscale Funnel
  -> Docker container on the Pop!_OS mini PC
  -> owner-scoped Supabase Postgres rows protected by RLS
  -> the same data in the web dashboard
```

The real verification set a 2,200 kcal goal, logged sourced bread nutrition,
changed the quantity from 150 g to 200 g, recalculated it to 532 kcal, survived
a container restart, and was then read correctly by ChatGPT as 532 kcal logged
and 1,668 kcal remaining.

## Current status

The personal MVP is live:

- ChatGPT discovers the MCP server.
- ChatGPT connects through Supabase OAuth as the single configured owner.
- Goals and food entries persist in Supabase Postgres with owner-only RLS.
- Entries can be created, read, quantity-corrected, and explicitly deleted.
- Quantity changes recalculate from immutable source-label facts.
- The authenticated dashboard shows the same daily goal and food log.
- Docker runs the app on the mini PC and Tailscale Funnel exposes HTTPS on port
  10000 without changing the host's existing Serve routes.
- Destructive and read-only actions advertise accurate MCP safety annotations.
- All automated tests and the real ChatGPT web E2E pass.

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
- [ChatGPT usage and skill installation](docs/CHATGPT_USAGE.md)

The reusable workflow skill lives at
[`use-sergio-calories`](.agents/skills/use-sergio-calories/SKILL.md). It tells
ChatGPT how to minimize tool calls, resolve nutrition evidence, correct
quantities without replacing evidence, require deletion confirmation, and
suggest meals from conversation-local fridge or pantry foods.

## Run locally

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

The container binds the Python service to the host's loopback interface:

```bash
cp .env.example .env
docker compose up --build -d
curl http://127.0.0.1:8000/health
```

Memory mode remains available only for disposable local development. Follow the
[deployment guide](docs/DEPLOYMENT.md) before exposing any new deployment.

For the complete temporary-tunnel and ChatGPT developer-mode procedure, see the
[development guide](docs/DEVELOPMENT.md).

## Safety

This is a personal tracking tool, not medical or dietary advice. Keep nutrition
facts attributable to a real label or named source, keep Supabase secrets out of
Git, and never replace the publishable key with a service-role key.

## License

[MIT](LICENSE)
