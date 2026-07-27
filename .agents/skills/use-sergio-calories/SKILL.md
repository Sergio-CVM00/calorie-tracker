---
name: use-sergio-calories
description: Operate the Sergio Calories ChatGPT plugin safely and efficiently to inspect daily calorie and macro status, set the owner's explicit goal, log food from attributable label evidence, correct quantities, delete confirmed entries, and suggest meals from available foods. Use for calorie-log questions, food logging or corrections, remaining-budget meal planning, fridge or pantry combinations, and troubleshooting apparent disagreement between the conversation and the durable diary.
---

# Use Sergio Calories

Use the connected `Sergio Calories` app as the source of truth for goals and
food logs. Treat conversation memory only as user input, never as stored state.

## Choose the smallest workflow

- For today's total, remaining budget, or a meal suggestion, call
  `get_daily_status` once.
- For an explicit goal change, call `set_nutrition_goal` once with only values
  chosen by the user.
- For a known entry correction, use its ID from the current status or
  `list_food_entries`, then call `update_food_entry_quantity`.
- For deletion, identify the exact entry and obtain explicit confirmation
  before calling `delete_food_entry` with `confirm=true`.
- For historical work, pass the requested `local_date` in `YYYY-MM-DD`.

Read [references/tool-contracts.md](references/tool-contracts.md) when exact
arguments, source fields, or mutation sequencing are needed.

## Log food from evidence

Use this source priority:

1. A product label supplied by the user.
2. An exact official manufacturer or Mercadona label.
3. An exact FatSecret España product entry.
4. A generic FatSecret España food entry.

Use similar-word searches only to find candidates. Do not treat similarity as
proof. When two plausible products or portions materially differ, present two
or three candidates and ask the user to choose.

Before calling `log_manual_label_food`, establish:

- exact food or product name;
- consumed quantity and unit;
- label basis such as 100 g, 100 ml, or one unit;
- calories and available macros per basis;
- human-readable source name and reference;
- source URL when available.

Never use model recall as nutrition evidence. Never silently substitute a
different product. The logged unit must match the source basis unit unless the
source explicitly provides the conversion.

## Correct quantities

Use `update_food_entry_quantity`; do not delete and recreate the entry. The
server recalculates calories and macros from the immutable saved basis. Report
the new quantity and recalculated totals returned by the tool.

If the user changes the product, label basis, or nutrition facts rather than
only the quantity, treat that as replacing the entry: confirm the intended
replacement before deleting the old entry and logging the new evidence.

## Suggest what to eat

Call `get_daily_status` first. Ask for available fridge or pantry foods only
when the user has not already supplied them. The MVP does not persist pantry
inventory, so treat that list as conversation-local.

If no goal exists, ask the user to choose one before claiming a meal fits. If
some macros are unset, optimize only against calories and the macros that are
present; identify the missing constraints.

Offer up to three practical options. For each option:

- state quantities;
- estimate nutrition only from supplied or attributable evidence;
- show how it fits the remaining calories and known macros;
- identify any missing nutrition evidence or approximate conversion.

Do not log a suggestion. Log it only after the user explicitly says they ate it
or asks to record it.

## Keep calls efficient

- Reuse a fresh `get_daily_status` result within the same answer.
- Do not call both `get_nutrition_goal` and `get_daily_status` when the latter
  already returns the goal.
- Use mutation return values instead of immediately rereading, unless the
  mutation response lacks the requested daily aggregate.
- Resolve all nutrition evidence before making a write call.
- Ask one focused clarification containing every material ambiguity.

## Safety boundary

- Do not prescribe a medical or weight-loss target.
- Do not set or change a goal without explicit user-provided values.
- Do not invent missing calories or macros.
- Do not delete without explicit confirmation.
- Do not expose tokens, owner IDs, Supabase keys, or session credentials.
- State that the tracker is not medical advice when the request becomes
  clinical or health-critical.
