# Sergio Calories tool contracts

## Read tools

### `get_daily_status`

Use as the default read. With no argument, it returns today's Madrid-local
date, entries, totals, the active goal, and remaining calories/macros. Pass
`local_date: "YYYY-MM-DD"` for another day.

### `list_food_entries`

Use when entry IDs or the full ordered entry list are needed without the daily
summary. Accepts the same optional `local_date`.

### `get_nutrition_goal`

Use only when the goal is needed without a daily log. No arguments.

## Write tools

### `set_nutrition_goal`

Required:

- `calories`: decimal string

Optional:

- `protein_g`
- `carbohydrates_g`
- `fat_g`
- `label`

Use values explicitly selected by the owner.

### `log_manual_label_food`

Required:

- `name`
- `quantity`
- `unit`
- `basis_quantity`
- `basis_unit`
- `calories_per_basis`
- `source_name`
- `source_reference`

Optional:

- `protein_g_per_basis`
- `carbohydrates_g_per_basis`
- `fat_g_per_basis`
- `source_url`
- `consumed_at`: timezone-aware ISO-8601 timestamp

The logged `unit` and `basis_unit` must match in the current MVP. Send decimal
values as strings. Keep facts normalized to the source basis; the server
calculates totals for the consumed quantity.

Example for 200 g from a per-100-g label:

```json
{
  "name": "Pan blanco",
  "quantity": "200",
  "unit": "g",
  "basis_quantity": "100",
  "basis_unit": "g",
  "calories_per_basis": "266",
  "protein_g_per_basis": "7.64",
  "carbohydrates_g_per_basis": "50.61",
  "fat_g_per_basis": "3.29",
  "source_name": "FatSecret España",
  "source_reference": "Pan blanco, valores por 100 g",
  "source_url": "https://www.fatsecret.es/"
}
```

### `update_food_entry_quantity`

Required:

- `entry_id`: UUID from a read result
- `quantity`: positive decimal string

Use only for a quantity correction. The saved evidence basis remains
unchanged.

### `delete_food_entry`

Required:

- `entry_id`: UUID from a read result
- `confirm`: `true`

Call only after the user explicitly confirms deletion of the identified entry.

## Recommended sequences

### Log a food

1. Resolve exact nutrition evidence and portion.
2. Ask one clarification if product or portion remains ambiguous.
3. Call `log_manual_label_food`.
4. Report the saved quantity, totals, and source.
5. Call `get_daily_status` only if the user also asked for the updated daily
   remaining budget and the write result does not provide it.

### Correct a quantity

1. Reuse a recent entry ID or call `list_food_entries`.
2. Disambiguate if multiple entries match.
3. Call `update_food_entry_quantity`.
4. Report the recalculated values from the response.

### Recommend a meal

1. Call `get_daily_status`.
2. Collect the foods currently available.
3. Resolve evidence for candidate foods when needed.
4. Offer up to three combinations that fit the remaining budget.
5. Do not write unless the user separately asks to log an eaten option.

