-- Unikat – database tables and access rules (Supabase / Postgres).
-- Players sign in anonymously; each player can only write their own rows.

create table if not exists public.plays (
  id uuid primary key references auth.users(id) on delete cascade,
  day text not null check (char_length(day) <= 20),
  a jsonb not null default '[]', t jsonb not null default '[]', p jsonb not null default '[]',
  s jsonb not null default '[]', x jsonb not null default '[]',
  cc text not null check (cc in ('sk','cz','pl','hu','gl')),
  nm text check (nm is null or char_length(nm) <= 20),
  updated_at timestamptz not null default now(),
  check (jsonb_typeof(a)='array' and jsonb_array_length(a) <= 8 and jsonb_typeof(t)='array' and jsonb_array_length(t) <= 8
     and jsonb_typeof(p)='array' and jsonb_array_length(p) <= 8 and jsonb_typeof(s)='array' and jsonb_array_length(s) <= 8
     and jsonb_typeof(x)='array' and jsonb_array_length(x) <= 8)
);
create index if not exists plays_day_idx on public.plays(day);
alter table public.plays enable row level security;
drop policy if exists "plays are public" on public.plays;
create policy "plays are public" on public.plays for select to anon, authenticated using (true);
drop policy if exists "players add their own play" on public.plays;
create policy "players add their own play" on public.plays for insert to authenticated with check (id = auth.uid());
drop policy if exists "players update their own play" on public.plays;
create policy "players update their own play" on public.plays for update to authenticated using (id = auth.uid()) with check (id = auth.uid());

create table if not exists public.user_data (
  uid uuid not null references auth.users(id) on delete cascade,
  doc text not null check (char_length(doc) <= 40),
  body jsonb not null check (pg_column_size(body) < 65536),
  updated_at timestamptz not null default now(),
  primary key (uid, doc)
);
alter table public.user_data enable row level security;
drop policy if exists "players own their data" on public.user_data;
create policy "players own their data" on public.user_data for all to authenticated using (uid = auth.uid()) with check (uid = auth.uid());

create table if not exists public.suggestions (
  id bigserial primary key,
  q text not null check (char_length(q) <= 200),
  v text not null check (char_length(v) between 1 and 80),
  lang text check (char_length(lang) <= 2),
  ts timestamptz not null default now()
);
alter table public.suggestions enable row level security;
drop policy if exists "players send suggestions" on public.suggestions;
create policy "players send suggestions" on public.suggestions for insert to authenticated with check (true);

grant select on public.plays to anon, authenticated;
grant insert, update on public.plays to authenticated;
grant select, insert, update, delete on public.user_data to authenticated;
grant insert on public.suggestions to authenticated;
grant usage, select on sequence public.suggestions_id_seq to authenticated;

-- Player feedback (💬 button), read in the weekly review. Players can only insert; nobody can read it through the API.
create table if not exists public.feedback (
  id bigserial primary key,
  uid uuid not null default auth.uid() references auth.users(id) on delete cascade,
  msg text not null check (char_length(msg) between 3 and 1000),
  lang text check (char_length(lang) <= 2),
  cc text check (char_length(cc) <= 2),
  nm text check (char_length(nm) <= 20),
  ts timestamptz not null default now()
);
alter table public.feedback enable row level security;
drop policy if exists feedback_insert on public.feedback;
create policy feedback_insert on public.feedback for insert to authenticated with check (uid = auth.uid());
revoke all on public.feedback from anon, authenticated;
grant insert (msg, lang, cc, nm) on public.feedback to authenticated;
grant usage on sequence public.feedback_id_seq to authenticated;
-- at most 10 messages per player per day
create or replace function public.feedback_limit() returns trigger language plpgsql security definer set search_path = public as $$
begin
  if (select count(*) from public.feedback where uid = new.uid and ts > now() - interval '1 day') >= 10 then
    raise exception 'feedback limit';
  end if;
  return new;
end $$;
drop trigger if exists feedback_limit on public.feedback;
create trigger feedback_limit before insert on public.feedback for each row execute function public.feedback_limit();
revoke all on function public.feedback_limit() from public, anon, authenticated;
