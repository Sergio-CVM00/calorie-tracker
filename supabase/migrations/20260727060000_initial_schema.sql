create extension if not exists pgcrypto;

create table public.nutrition_goals (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users(id) on delete cascade,
    label text,
    calories numeric(8, 2) not null check (calories > 0),
    protein_g numeric(8, 2) check (protein_g is null or protein_g >= 0),
    carbohydrates_g numeric(8, 2)
        check (carbohydrates_g is null or carbohydrates_g >= 0),
    fat_g numeric(8, 2) check (fat_g is null or fat_g >= 0),
    timezone text not null default 'Europe/Madrid',
    active_from date not null default current_date,
    active_until date,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    check (active_until is null or active_until >= active_from)
);

create unique index one_active_nutrition_goal_per_owner
    on public.nutrition_goals (owner_id)
    where active_until is null;

create table public.food_entries (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null references auth.users(id) on delete cascade,
    name text not null check (length(trim(name)) > 0),
    consumed_at timestamptz not null default now(),
    local_date date not null,
    quantity numeric(10, 3) not null check (quantity > 0),
    unit text not null check (length(trim(unit)) > 0),
    basis_quantity numeric(10, 3) not null check (basis_quantity > 0),
    basis_unit text not null check (length(trim(basis_unit)) > 0),
    calories_per_basis numeric(10, 3) not null
        check (calories_per_basis >= 0),
    protein_g_per_basis numeric(10, 3)
        check (protein_g_per_basis is null or protein_g_per_basis >= 0),
    carbohydrates_g_per_basis numeric(10, 3)
        check (
            carbohydrates_g_per_basis is null
            or carbohydrates_g_per_basis >= 0
        ),
    fat_g_per_basis numeric(10, 3)
        check (fat_g_per_basis is null or fat_g_per_basis >= 0),
    calories numeric(10, 3) not null check (calories >= 0),
    protein_g numeric(10, 3)
        check (protein_g is null or protein_g >= 0),
    carbohydrates_g numeric(10, 3)
        check (carbohydrates_g is null or carbohydrates_g >= 0),
    fat_g numeric(10, 3) check (fat_g is null or fat_g >= 0),
    source_type text not null check (
        source_type in (
            'user_label',
            'official_label',
            'fatsecret_product',
            'fatsecret_generic'
        )
    ),
    source_name text not null check (length(trim(source_name)) > 0),
    source_url text,
    source_reference text,
    source_retrieved_at timestamptz not null default now(),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index food_entries_owner_day
    on public.food_entries (owner_id, local_date, consumed_at);

create or replace function public.set_updated_at()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

create trigger nutrition_goals_set_updated_at
before update on public.nutrition_goals
for each row execute function public.set_updated_at();

create trigger food_entries_set_updated_at
before update on public.food_entries
for each row execute function public.set_updated_at();

alter table public.nutrition_goals enable row level security;
alter table public.food_entries enable row level security;

create policy "Owners manage their nutrition goals"
on public.nutrition_goals
for all
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

create policy "Owners manage their food entries"
on public.food_entries
for all
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

revoke all on function public.set_updated_at() from public;
grant execute on function public.set_updated_at() to authenticated;
