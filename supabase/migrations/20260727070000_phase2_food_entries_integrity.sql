-- Phase 2 stores source nutrition as immutable facts and derives each logged
-- entry's totals from its quantity. Unit conversion is intentionally deferred.

drop policy if exists "Owners manage their nutrition goals"
    on public.nutrition_goals;

alter table public.nutrition_goals
    alter column calories type numeric(10, 3),
    alter column protein_g type numeric(10, 3),
    alter column carbohydrates_g type numeric(10, 3),
    alter column fat_g type numeric(10, 3);

create policy "Owners manage their nutrition goals"
on public.nutrition_goals
for all
to authenticated
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

drop policy if exists "Owners manage their food entries"
    on public.food_entries;

create policy "Owners manage their food entries"
on public.food_entries
for all
to authenticated
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

alter table public.food_entries
    add constraint food_entries_user_label_source_reference_required
    check (
        source_type <> 'user_label'
        or (
            source_reference is not null
            and length(btrim(source_reference)) > 0
        )
    ),
    add constraint food_entries_unit_matches_basis_unit
    check (unit = basis_unit);

create or replace function public.enforce_food_entry_integrity()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
    if tg_op = 'UPDATE' and (
        new.source_type is distinct from old.source_type
        or new.source_name is distinct from old.source_name
        or new.source_url is distinct from old.source_url
        or new.source_reference is distinct from old.source_reference
        or new.source_retrieved_at is distinct from old.source_retrieved_at
        or new.basis_quantity is distinct from old.basis_quantity
        or new.basis_unit is distinct from old.basis_unit
        or new.calories_per_basis is distinct from old.calories_per_basis
        or new.protein_g_per_basis is distinct from old.protein_g_per_basis
        or new.carbohydrates_g_per_basis is distinct from old.carbohydrates_g_per_basis
        or new.fat_g_per_basis is distinct from old.fat_g_per_basis
    ) then
        raise exception
            'food entry provenance and per-basis nutrition facts are immutable';
    end if;

    new.local_date := (new.consumed_at at time zone 'Europe/Madrid')::date;

    new.calories := round(
        new.quantity / new.basis_quantity * new.calories_per_basis,
        3
    );
    new.protein_g := case
        when new.protein_g_per_basis is null then null
        else round(new.quantity / new.basis_quantity * new.protein_g_per_basis, 3)
    end;
    new.carbohydrates_g := case
        when new.carbohydrates_g_per_basis is null then null
        else round(
            new.quantity / new.basis_quantity * new.carbohydrates_g_per_basis,
            3
        )
    end;
    new.fat_g := case
        when new.fat_g_per_basis is null then null
        else round(new.quantity / new.basis_quantity * new.fat_g_per_basis, 3)
    end;

    return new;
end;
$$;

create trigger food_entries_enforce_integrity
before insert or update on public.food_entries
for each row execute function public.enforce_food_entry_integrity();

revoke all on function public.enforce_food_entry_integrity() from public;
grant execute on function public.enforce_food_entry_integrity() to authenticated;
