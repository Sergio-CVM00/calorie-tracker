![Calories Tracker — personal nutrition, durable data, chat first](docs/assets/calories-tracker-header.png)

A small personal calorie and nutrition tracker operated through ordinary
ChatGPT conversations, powered by MCP.

## The short version

This project lets you log food, correct quantities, inspect calories and
macros, and ask what you can eat next from a normal ChatGPT conversation. The
same durable data is visible in a small web dashboard.

It is a **single-person, self-hosted project**, not a consumer app with a
one-click signup.

## Why not just create a ChatGPT Project?

For many people, that is the best place to start.

A [ChatGPT Project](https://help.openai.com/en/articles/10169521-projects-in-chatgpt)
can keep related chats, uploaded files, and project instructions together. It
has built-in memory and is available with free and paid ChatGPT plans. You can
create one in a few minutes, paste your calorie target into its instructions,
and tell ChatGPT what you ate.

**If that already works for you, do not deploy this application.**

This tracker exists for the point where “remember this for me” needs to become
“store, calculate, and show this reliably.” A ChatGPT Project provides useful
conversation context; Calories Tracker adds a small application and database
behind the conversation.

| | ChatGPT Project + instructions | Calories Tracker |
| --- | --- | --- |
| Setup | A few minutes | Usually 30–60 minutes with an agent and a prepared mini PC |
| Food history | Kept as chats and project context | Stored as structured, dated database records |
| Quantity corrections | Ask ChatGPT to reinterpret the conversation | Change 150 g to 200 g and recalculate from the saved per-100-g facts |
| Daily totals | ChatGPT derives them from available context | The server calculates them from the saved entries |
| Separate dashboard | No dedicated food diary view | Included |
| Nutrition sources | You must keep the evidence clear in the chat | Source name, URL, and label facts are stored with the entry |
| Across new chats | Depends on the project context ChatGPT uses | Reads the same database truth every time |
| Maintenance | Almost none | You operate Docker, Supabase, Tailscale, and the mini PC |
| Best fit | Trying the idea or keeping an informal diary | A dependable personal log used for weeks or months |

### Choose the simple ChatGPT Project when

- You are testing the habit for a few days.
- You are happy to tell ChatGPT your current total again when needed.
- Occasional manual checking or correction is acceptable.
- You do not need a dashboard or a structured history.
- Zero setup matters more than automation.

### Choose Calories Tracker when

- You want the log to survive independently of any particular chat.
- Exact quantity edits and repeatable macro calculations matter.
- You want ChatGPT and a web dashboard to show the same records.
- You want every food entry tied to an attributable label or nutrition source.
- You prefer narrow actions, explicit deletion confirmation, and owner-only
  database access over relying on instructions alone.

The trade-off is real: this repository gives you more control and reliability,
but also gives you a small service to maintain. It is an upgrade path for
people who have outgrown a prompt, not a requirement for tracking calories
with ChatGPT.

## What daily use looks like

After the one-time setup, you use the regular ChatGPT app on your phone or
computer. There is no Codex, terminal, or configuration in the daily workflow:
just describe what you ate or ask what fits your remaining macros.

![Everyday Calories Tracker flow: chat normally, save the entry, and see the same diary](docs/assets/calories-tracker-daily-use.png)

## 1. What do I need?

| Requirement | Why |
| --- | --- |
| An eligible ChatGPT web workspace | Full MCP write actions currently require ChatGPT Business or Enterprise/Edu. Pro currently supports read/fetch MCP connections, but not this app's complete logging workflow. |
| A small computer that can stay on | A Linux mini PC, home server, or VPS runs the Docker container. This project was verified on Pop!_OS with a 16 GB mini PC; the application itself is lightweight. |
| A Supabase account | Stores goals and food entries in Postgres and provides the owner's OAuth login. |
| A Tailscale account | Gives the home-hosted server a stable HTTPS endpoint without buying a domain. |
| Docker Engine and Docker Compose | Runs the application reproducibly. |
| A coding agent with terminal access | Recommended for the fastest setup. Codex, Claude Code, Hermes, or a similar agent can follow the repository instructions. |
| About 10–20 minutes of your attention | You must sign in to accounts, approve OAuth access, and occasionally enter `sudo` locally. Do not give account passwords to the agent. |

You do **not** need an OpenAI API key. ChatGPT calls the MCP app through your
existing ChatGPT account.

## 2. Is it free?

**It can have zero additional monthly hosting cost if you already own the
computer and already have an eligible ChatGPT plan. It is not universally
free.**

| Component | Personal MVP cost |
| --- | --- |
| This repository | Free and open source under MIT |
| Supabase | Free plan is enough for a small personal diary; currently includes two active projects and 500 MB per database. Idle free projects may pause. |
| Tailscale | Personal plan is currently $0 for non-commercial home use. |
| Docker Engine | Free/open source on the Linux mini PC |
| Domain or VPS | Not required when using the mini PC and Tailscale Funnel |
| OpenAI API usage | None |
| ChatGPT | Requires your existing eligible subscription/workspace for the complete read/write experience |
| Hardware and electricity | Not included; the mini PC must remain powered and online |

Free-tier limits and ChatGPT availability can change. Check the current
[Supabase pricing](https://supabase.com/pricing),
[Tailscale Personal plan](https://tailscale.com/pricing), and
[ChatGPT MCP availability](https://help.openai.com/en/articles/12584461-developer-mode-and-full-mcp-apps-in-chatgpt-beta)
before starting.

## 3. How long does agent-assisted setup take?

These are practical estimates, not guarantees:

| Starting point | Expected elapsed time |
| --- | --- |
| Linux host already has Docker and Tailscale | About **30–60 minutes** |
| Clean Linux host plus new Supabase/Tailscale configuration | About **1–2 hours** |
| Manual setup without an agent | Usually **2–4 hours** |
| OAuth, DNS, plan access, or home-network troubleshooting | Allow additional time |

The repository is already built and tested, so the agent is configuring and
verifying it—not developing the application again.

### What the agent does

1. Audits the host without changing existing services.
2. Clones this repository and runs the test suite.
3. Creates or configures the Supabase project and applies the migrations.
4. Generates local secrets and writes the ignored `.env` file on the host.
5. Builds and starts the Docker container.
6. Exposes only the loopback service through Tailscale Funnel.
7. Helps create the OAuth-enabled ChatGPT app.
8. Runs a real test: write data, restart the container, read it through
   ChatGPT, and confirm the dashboard shows the same result.

### What you still do

- Sign in to Supabase, Tailscale, GitHub, and ChatGPT.
- Approve the ChatGPT OAuth connection.
- Enter `sudo` on the mini PC when Tailscale requires it.
- Review any action that could replace an existing route or expose a service.

### Prompt to give your coding agent

```text
Set up Calories Tracker from this repository for one personal owner.

Follow docs/DEPLOYMENT.md. First perform a read-only readiness audit. Preserve
all existing Tailscale Serve routes and use port 10000 for this app. Use the
Supabase free plan, the publishable key only, owner-only RLS, Docker Compose,
and Supabase OAuth. Never ask me to paste passwords or secret keys into chat.
Pause when I must sign in, approve OAuth, or enter sudo.

Do not declare success from unit tests alone. Verify a real food entry survives
a container restart, confirm anonymous Supabase access cannot read it, open the
dashboard, and make one real ChatGPT web request through the connected app.
Document the final URLs and commit any repository documentation changes.
```

For exact commands and security checks, continue with the
[mini PC deployment guide](docs/DEPLOYMENT.md).

## What is already proven?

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

## For developers: run locally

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
