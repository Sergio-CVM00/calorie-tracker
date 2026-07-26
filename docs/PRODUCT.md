# Product brief

## Problem

Calorie tracking is tedious when every food entry requires opening a dedicated
app and navigating a form. ChatGPT already provides a convenient conversational
interface, but conversation alone is not a reliable database or nutritional
source of truth.

This project combines:

- ChatGPT for natural-language interaction and meal reasoning.
- MCP tools for controlled reads and writes.
- A durable application database for goals and logs.
- A small web interface for direct review and correction.
- Attributable nutrition sources for food values.

## Primary user

The first version is for one person operating a private tracker. Multi-user
accounts, teams, subscriptions, and public marketplace distribution are outside
the MVP unless the design interview establishes that they are immediately
necessary.

## Jobs to be done

### Plan

Save a daily nutrition target and ask:

> I have 620 kcal remaining. What could I eat for dinner?

ChatGPT should read the current goal and log before suggesting food.

### Track

Create food-log entries from natural language, for example:

> Log one Mercadona high-protein yogurt.

The system should resolve the product, show the source and serving assumption,
and write only after ambiguity is acceptably low.

### Correct

Update or delete an entry:

> The yogurt was 200 g, not 125 g.

Mutations should use stable entry identifiers and preserve an audit-friendly
source reference.

### Review

Open a simple web page showing today’s entries, totals, goal, remaining calories,
and macro progress.

## Product principles

1. **Database state beats conversation memory.** Goals and logs live in the
   application database.
2. **Evidence beats model recall.** Saved nutritional values carry their source,
   retrieval time, serving basis, and resolved product identity.
3. **Ambiguity is visible.** The system asks when product or portion selection
   materially changes the result.
4. **One-person MVP first.** Avoid authentication and multi-tenancy until stable
   hosting requires them.
5. **One application, multiple interfaces.** MCP and web pages call the same
   application services.
6. **Suggestions do not silently write.** Meal advice is read-only; logging is a
   separate explicit action.

## Initial scope

Proposed MVP capabilities:

- Store one active daily calorie/macro goal.
- Store durable food entries in SQLite.
- Read a day’s totals and remaining budget.
- Create, update, and delete entries through MCP.
- Show today’s state in a server-rendered web page.
- Record manually supplied label values with source attribution.
- Add one nutrition provider adapter after the storage workflow is stable.

## Explicit non-goals

- Diagnosing health conditions.
- Automatically calculating a medically appropriate diet.
- Social feeds, coaching marketplaces, or household sharing.
- A React SPA or native mobile app.
- Microservices, background queues, event buses, or a separate analytics store.
- Letting model-generated nutritional guesses become authoritative records.

## Open decisions for the design interview

These are deliberately unresolved:

1. Is the “objective” an explicit set of daily numeric targets, or should the
   product calculate targets from weight, activity, and desired rate of change?
2. Which macros are mandatory in the first useful version?
3. How should day boundaries, timezone, and meals spanning midnight behave?
4. What is the minimum confirmation flow for ambiguous food and portion matches?
5. Should FatSecret be integrated through an API, licensed dataset, or
   attributable web result?
6. Are Mercadona product labels captured manually first or automatically
   extracted?
7. Is the first web interface read-only, or must it support editing immediately?
8. When does this become multi-user, and therefore require authentication?
