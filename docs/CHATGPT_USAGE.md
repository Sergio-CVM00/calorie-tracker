# Using Sergio Calories in ChatGPT

`Sergio Calories` has two complementary parts:

- the connected app provides authenticated MCP tools and durable Supabase data;
- the `use-sergio-calories` skill teaches ChatGPT the safest and shortest
  workflow for using those tools.

The app remains authoritative. The skill does not store goals, food logs,
credentials, or pantry inventory.

## Install the skill

The uploadable skill folder is:

```text
.agents/skills/use-sergio-calories/
```

To make a single uploadable archive from a cloned repository:

```bash
(cd .agents/skills && zip -r ../../use-sergio-calories.zip use-sergio-calories)
```

In ChatGPT:

1. Open your profile and select **Skills**.
2. Select **Create**, then **Upload from your computer**.
3. Upload the generated `use-sergio-calories.zip` archive.
4. Wait for ChatGPT's safety scan and review it if prompted.
5. Keep the existing **Sergio Calories** app connected.

ChatGPT skills and connected apps are separate: the skill supplies workflow
instructions, while the app supplies the live tools and data.

## Useful prompts

Read today's status:

```text
Use Sergio Calories to tell me today's goal, logged calories, remaining
calories, and macros.
```

Log from a label:

```text
I ate 180 g of this product. Use the values on this label and log it with
Sergio Calories.
```

Correct a quantity:

```text
The bread entry was 220 g, not 200 g. Correct its quantity and tell me the new
calories.
```

Plan from available food:

```text
Using my remaining calories and macros, suggest up to three dinners from eggs,
chicken breast, rice, tomatoes, and Greek yogurt. Do not log anything.
```

Delete safely:

```text
Show me today's entries first. I will tell you which one to delete.
```

## Expected behavior

- Read durable status before making a remaining-budget recommendation.
- Prefer a supplied real label, then an official product label, then an exact
  or generic FatSecret España entry.
- Use similar-word searches only to identify candidates.
- Ask when product identity or serving size is materially ambiguous.
- Correct quantities using the update tool so the server recalculates from the
  original source basis.
- Never log suggestions automatically.
- Require explicit confirmation before deletion.

## Current limitation

The MVP does not persist fridge or pantry inventory. Provide available foods in
the current conversation. A future module can add durable inventory without
changing the existing food-log authority.

## OpenAI references

- [Skills in ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)
- [Plugins in ChatGPT and Codex](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt-and-codex)
- [Developer mode and MCP apps in ChatGPT](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta)
