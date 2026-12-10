-- Smart Inventory Tracker: Complete Registration & Admin Approval SQL Repair
-- Safe to run multiple times in Supabase Dashboard -> SQL Editor -> New query -> Run.
-- Prerequisites: create vikas@aristo-india.com in Authentication -> Users (Auto Confirm ON).

-- 1. Admin recognizer (matches vikas@aristo-india.com)
create or replace function public.is_admin()
returns boolean
language sql
stable
as $$
  select lower(coalesce(auth.jwt() ->> 'email', '')) in ('vikas@aristo-india.com', 'vikas@aristo.in');
$$;

grant execute on function public.is_admin() to anon, authenticated;

-- 2. Ensure registration_requests table + strict RLS policies exist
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

drop policy if exists "Anyone can submit a pending request" on public.registration_requests;
create policy "Anyone can submit a pending request"
  on public.registration_requests for insert
  to anon, authenticated
  with check (status = 'pending');

drop policy if exists "Read own or all if admin" on public.registration_requests;
create policy "Read own or all if admin"
  on public.registration_requests for select
  to authenticated
  using (lower(email) = lower(auth.jwt() ->> 'email') or public.is_admin());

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

-- 3. Ensure admins can manage approved profiles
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

-- 4. Public RPC for reliable submissions & re-applications after rejection
create or replace function public.submit_registration_request(
  p_email text,
  p_name text,
  p_designation text default '',
  p_company text default 'KBROS ARISTO PVT. LTD.',
  p_branch text default 'Bangalore Main Facility',
  p_division text default '',
  p_requested_role text default 'stores',
  p_landing_screen text default 'screen-3',
  p_sub_category text default 'all'
)
returns text
language plpgsql
security definer
set search_path = public
as $$
declare
  v_email text := lower(trim(coalesce(p_email, '')));
  v_existing_status text;
  v_has_profile boolean := false;
begin
  if v_email = '' or position('@' in v_email) = 0 then
    raise exception 'Valid email address is required';
  end if;

  select exists(select 1 from public.profiles where lower(email) = v_email) into v_has_profile;
  select status into v_existing_status from public.registration_requests where lower(email) = v_email limit 1;

  if v_has_profile or v_existing_status = 'approved' then
    return 'already_approved';
  end if;

  if v_existing_status = 'pending' then
    update public.registration_requests
       set name = coalesce(nullif(trim(p_name), ''), name),
           designation = coalesce(nullif(trim(p_designation), ''), designation),
           company = coalesce(nullif(trim(p_company), ''), company),
           branch = coalesce(nullif(trim(p_branch), ''), branch),
           division = coalesce(nullif(trim(p_division), ''), division),
           requested_role = coalesce(nullif(trim(p_requested_role), ''), requested_role),
           landing_screen = coalesce(nullif(trim(p_landing_screen), ''), landing_screen),
           sub_category = coalesce(nullif(trim(p_sub_category), ''), sub_category),
           created_at = now()
     where lower(email) = v_email;
    return 'already_pending';
  end if;

  if v_existing_status = 'rejected' then
    update public.registration_requests
       set name = coalesce(nullif(trim(p_name), ''), name),
           designation = coalesce(nullif(trim(p_designation), ''), designation),
           company = coalesce(nullif(trim(p_company), ''), company),
           branch = coalesce(nullif(trim(p_branch), ''), branch),
           division = coalesce(nullif(trim(p_division), ''), division),
           requested_role = coalesce(nullif(trim(p_requested_role), ''), requested_role),
           landing_screen = coalesce(nullif(trim(p_landing_screen), ''), landing_screen),
           sub_category = coalesce(nullif(trim(p_sub_category), ''), sub_category),
           status = 'pending',
           created_at = now()
     where lower(email) = v_email;
    return 'resubmitted';
  end if;

  insert into public.registration_requests (
    email, name, designation, company, branch, division,
    requested_role, landing_screen, sub_category, status
  ) values (
    v_email, trim(p_name), trim(p_designation), trim(p_company), trim(p_branch), trim(p_division),
    trim(p_requested_role), trim(p_landing_screen), trim(p_sub_category), 'pending'
  );

  return 'created';
end;
$$;

revoke all on function public.submit_registration_request(text, text, text, text, text, text, text, text, text) from public;
grant execute on function public.submit_registration_request(text, text, text, text, text, text, text, text, text) to anon, authenticated;

-- 5. Ensure approved users can read their own profile row
drop policy if exists "Users read their own profile" on public.profiles;
create policy "Users read their own profile"
  on public.profiles for select
  to authenticated
  using (lower(email) = lower(auth.jwt() ->> 'email'));

-- 6. Admin-only helper to check & confirm approved users in Supabase Auth (fixes "Email not confirmed")
create or replace function public.admin_check_or_confirm_auth_user(
  p_email text,
  p_confirm boolean default true
)
returns text
language plpgsql
security definer
set search_path = public, auth
as $$
declare
  v_email text := lower(trim(coalesce(p_email, '')));
  v_uid uuid;
  v_confirmed timestamptz;
begin
  if not public.is_admin() then
    raise exception 'Unauthorized: Admin only';
  end if;
  if v_email = '' then
    return 'invalid_email';
  end if;

  select id, email_confirmed_at
    into v_uid, v_confirmed
    from auth.users
   where lower(email) = v_email
   limit 1;

  if v_uid is null then
    return 'no_auth_user';
  end if;

  if v_confirmed is not null then
    return 'confirmed';
  end if;

  if p_confirm then
    update auth.users
       set email_confirmed_at = now()
     where id = v_uid
       and email_confirmed_at is null;
    return 'confirmed_now';
  end if;

  return 'unconfirmed';
end;
$$;

revoke all on function public.admin_check_or_confirm_auth_user(text, boolean) from public;
grant execute on function public.admin_check_or_confirm_auth_user(text, boolean) to authenticated;

-- 7. Confirm any already-approved users in auth.users who are still blocked by pending email confirmation
update auth.users u
   set email_confirmed_at = coalesce(u.email_confirmed_at, now())
 where u.email_confirmed_at is null
   and (
     exists (select 1 from public.profiles p where lower(p.email) = lower(u.email))
     or exists (select 1 from public.registration_requests r where lower(r.email) = lower(u.email) and r.status = 'approved')
   );
