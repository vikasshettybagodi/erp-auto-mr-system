-- Smart Inventory Tracker: registration approvals
-- Run AFTER supabase_profiles_setup.sql.
-- Supabase: SQL Editor > New query > paste > Run. Safe to run more than once.

-- 1. The ONLY administrator and approver is vikas@aristo-india.com.
--    IMPORTANT: create this user in Authentication > Users (with Auto Confirm) BEFORE running this script.
create or replace function public.is_admin()
returns boolean
language sql
stable
as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) = 'vikas@aristo-india.com';
$$;

-- 2. Registration requests waiting for approval
create table if not exists public.registration_requests (
  email text primary key,
  name text not null,
  designation text,
  company text,
  branch text,
  division text,
  requested_role text,
  landing_screen text,
  sub_category text,
  status text not null default 'pending' check (status in ('pending','approved','rejected')),
  created_at timestamptz not null default now()
);

alter table public.registration_requests enable row level security;

-- Anyone can submit a request, but only as "pending"
drop policy if exists "Anyone can submit a pending request" on public.registration_requests;
create policy "Anyone can submit a pending request"
  on public.registration_requests for insert
  to anon, authenticated
  with check (status = 'pending');

-- A person can see their own request; administrators can see all
drop policy if exists "Read own or all if admin" on public.registration_requests;
create policy "Read own or all if admin"
  on public.registration_requests for select
  to authenticated
  using (lower(email) = lower(auth.jwt() ->> 'email') or public.is_admin());

-- Only administrators can approve, reject or remove requests
drop policy if exists "Admins update requests" on public.registration_requests;
create policy "Admins update requests"
  on public.registration_requests for update
  to authenticated
  using (public.is_admin()) with check (public.is_admin());

drop policy if exists "Admins delete requests" on public.registration_requests;
create policy "Admins delete requests"
  on public.registration_requests for delete
  to authenticated
  using (public.is_admin());

-- 3. Only administrators can create or change approved profiles
drop policy if exists "Admins read all profiles" on public.profiles;
create policy "Admins read all profiles"
  on public.profiles for select
  to authenticated
  using (public.is_admin());

drop policy if exists "Admins add profiles" on public.profiles;
create policy "Admins add profiles"
  on public.profiles for insert
  to authenticated
  with check (public.is_admin());

drop policy if exists "Admins edit profiles" on public.profiles;
create policy "Admins edit profiles"
  on public.profiles for update
  to authenticated
  using (public.is_admin()) with check (public.is_admin());

drop policy if exists "Admins delete profiles" on public.profiles;
create policy "Admins delete profiles"
  on public.profiles for delete
  to authenticated
  using (public.is_admin());
