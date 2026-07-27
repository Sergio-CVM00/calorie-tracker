# Architecture

## Recommendation

Build a modular monolith: one Python application, one Supabase Postgres
database, one deployment, and two interfaces.

```text
ChatGPT ── HTTPS MCP ─┐
                      │    Tailscale Funnel
Browser ── HTTPS UI ──┴───────────┬───────────────┐
                                  │ Docker        │
                                  │ Python app    │──> Supabase Postgres
                                  └──────┬────────┘
                                         │
                              Nutrition source adapters
```

This keeps deployment and debugging simple while preserving boundaries that can
be tested independently.

## Proposed modules

The names below describe responsibilities, not a requirement to create every
file immediately.

### Domain

Owns plain data and invariants:

- `NutritionGoal`
- `FoodEntry`
- `NutritionFacts`
- `NutritionSource`
- daily totals and remaining-budget calculations

It knows nothing about MCP, HTTP, SQLite, FatSecret, or ChatGPT.

### Application services

Owns use cases:

- set or read the active goal
- log resolved food
- list a day’s entries
- update an entry
- delete an entry
- compute the daily status
- find foods appropriate for the remaining budget

Both MCP tools and web routes call these services.

### Storage

Repository interfaces isolate the domain from Supabase Postgres. Use ordinary
SQL migrations and test the application services against a repository test
double. Local in-memory storage remains useful only for the fake-data POC.

### Nutrition sources

Each adapter converts an external source into the same `NutritionFacts` result:

```text
FatSecret adapter ─┐
Mercadona adapter ─┼─> NutritionFacts + source evidence
Manual label ──────┘
```

Every resolved result should include:

- canonical display name
- serving amount and unit
- calories
- protein, carbohydrates, and fat when available
- source type
- source URL or label reference
- source retrieval time

Provider-specific parsing must not leak into logging or UI code.

### MCP interface

Thin tool handlers translate MCP inputs into application-service calls and
return structured results.

Proposed tools:

- `get_nutrition_goal`
- `set_nutrition_goal`
- `get_daily_status`
- `search_food`
- `log_food`
- `update_food_entry`
- `delete_food_entry`

Avoid a single multipurpose tool with a `mode` argument.

### Web interface

Use server-rendered HTML from the same Python process. The first page should
show:

- today’s goal and remaining calories
- macro progress
- food entries and totals
- source links
- controls for editing logged quantity with server-side recalculation

A separate frontend build is not justified for the MVP.

## ChatGPT skills versus MCP tools

MCP tools own trusted data access and mutations. Skills, if added, should only
coordinate tools and conversational behavior.

Two possible skills are enough:

### Food logger

1. Search for a food or accept label data.
2. Resolve product and portion ambiguity.
3. Show the values and source.
4. Call `log_food` only after the user’s request is clear.

### Remaining-budget meal coach

1. Read the goal and current daily status.
2. Read dietary preferences supplied in the conversation or profile.
3. Search attributable food candidates.
4. Suggest options that fit the remaining budget.
5. Never log a suggestion automatically.

Do not create separate skills for CRUD operations; those are MCP tools.

## Suggested code shape after Phase 1

```text
calorie_tracker/
├── domain.py
├── services.py
├── repositories.py
├── storage/
│   └── supabase.py
├── nutrition/
│   ├── base.py
│   ├── fatsecret.py
│   ├── mercadona.py
│   └── manual_label.py
├── interfaces/
│   ├── mcp.py
│   └── web.py
└── app.py
```

Split a file only when the boundary becomes real. The architecture is a map, not
a demand for empty abstractions.

## Security progression

1. Local fake-data POC: no authentication and no stable public endpoint.
2. Single-owner deployment: OAuth, owner-scoped records, and authorization on
   every service call.
3. Any future multi-user product: registration and explicit tenant isolation.

Authentication should arrive before real personal nutrition data is exposed to
a stable public endpoint.
