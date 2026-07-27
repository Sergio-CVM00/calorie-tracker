# Product decisions

Accepted decisions from the MVP design interview. These are defaults until
usage proves that one needs to change.

## User and objective

- The MVP is exclusively for one owner.
- The owner sets the daily nutrition objective manually; the application does
  not calculate a medical or weight-loss prescription.
- Daily calories are required. Protein, carbohydrates, fat, and a short label
  such as `cut` or `maintenance` are optional.
- The active objective recurs every day.
- Timestamps are stored in UTC and grouped into calendar days using the
  configured timezone, initially `Europe/Madrid`.

## Food log

- ChatGPT can create, read, update, and delete entries.
- Entries may be backdated so previous days can be corrected.
- Source nutrition is normalized to a basis such as 100 g, 100 ml, or one
  attributable unit. Logged quantity is stored separately.
- Quantity changes are a required MVP workflow. Changing 150 g of bread to
  200 g recalculates calories and macros on the server.
- Unit conversion is accepted only when the source provides the necessary
  conversion, such as a known weight per unit.
- The first web dashboard must support quantity corrections as well as review.

## Nutrition evidence

Source priority is:

1. A real product label supplied by the owner.
2. An exact official manufacturer or Mercadona label.
3. An exact FatSecret product entry.
4. A generic FatSecret food entry.
5. Other web results for discovery only.

Fuzzy searching and similar terms may help find candidates, but do not lower
the evidence requirement. Auto-selection is allowed only for one strong product
match with an explicit portion. Otherwise ChatGPT presents two or three choices.
Saved entries retain the source reference, serving basis, and retrieved values.
Model memory is never a nutritional source of truth.

## Meal suggestions

- ChatGPT reads the remaining calories and optional macros before suggesting a
  meal.
- The owner may provide temporary constraints and a temporary list of food
  available in the fridge or pantry.
- The first version does not maintain a persistent pantry inventory.
- Suggestions show three practical options with quantities, nutrition, source
  evidence, and how each fits the remaining budget.
- Suggestions never create log entries automatically.

## Application shape

- Build one modular Python application with MCP and server-rendered HTML
  interfaces over the same application services.
- Use Supabase Postgres for durable MVP data.
- Keep an owner identifier in persisted records without building registration,
  teams, subscriptions, or administration.
- Use OAuth before a stable public endpoint carries real nutrition data or
  exposes write tools.
- CRUD is expressed as narrow MCP tools. Conversational skills may orchestrate
  food logging and remaining-budget meal suggestions, but never become an
  independent data store.

## Hosting

- Keep the personal MVP at zero hosting cost and accept home-host availability
  tradeoffs.
- Run the application as a Docker Compose project on the owner's Pop!_OS mini
  PC.
- Keep durable data in the Supabase free tier.
- Use the installed Tailscale client and a stable Tailscale Funnel HTTPS
  endpoint after authentication exists.
- Preserve the mini PC's existing Tailscale Serve routes on ports 443 and 8443.
  Port 10000 is the proposed Funnel listener for this application.
