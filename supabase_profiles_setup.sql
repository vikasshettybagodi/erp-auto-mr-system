-- Smart Inventory Tracker: staff profiles for Supabase login
-- Run this once in Supabase: SQL Editor > New query > paste > Run.
-- It stores NO passwords. Passwords live only in Supabase Authentication.

create table if not exists public.profiles (
  email text primary key,
  name text,
  title text,
  facility text,
  category text,
  division text,
  sub_category text,
  role text not null,
  custody_key text,
  landing_screen text,
  department text,
  access_note text
);

alter table public.profiles enable row level security;

drop policy if exists "Users read their own profile" on public.profiles;
create policy "Users read their own profile"
  on public.profiles for select
  to authenticated
  using (lower(email) = lower(auth.jwt() ->> 'email'));

-- No insert, update or delete policy: only you (in the dashboard) can change profiles.

insert into public.profiles
  (email, name, title, facility, category, division, sub_category, role, custody_key, landing_screen, department, access_note)
values
  ('prod.verticals@aristo.in', 'Production Manager', 'Production Manager &bull; Aristo Verticals', 'Aristo Verticals Production (Sliding Systems & Profiles)', 'Aristo Verticals Production', 'Aristo Vertical', 'verticals', 'production', null, 'screen-8', 'Production', 'Access: Give access to the only Verticals Production Dashboard'),
  ('gm.verticals@aristo.in', 'General Manager', 'General Manager &bull; Aristo Verticals', 'Aristo Verticals Production (Slim Frame Partitions)', 'Aristo Verticals Production', 'Aristo Vertical', 'verticals', 'production', null, 'screen-8', 'Production', 'Access: Give access to the only Verticals Production Dashboard'),
  ('prod.cabinetry@aristo.in', 'Production Manager', 'Production Manager &bull; Aristo Cabinetry', 'Aristo Cabinetry Production (Kitchen Carcass & Drawers)', 'Aristo Cabinetry Production', 'Aristo Cabinetry', 'cabinetry', 'production', null, 'screen-8', 'Production', 'Access: Give access to the only Cabinetry Production Dashboard'),
  ('gm.cabinetry@aristo.in', 'General Manager', 'General Manager &bull; Aristo Cabinetry', 'Aristo Cabinetry Production (Fluted Shutters & Veneer)', 'Aristo Cabinetry Production', 'Aristo Cabinetry', 'cabinetry', 'production', null, 'screen-8', 'Production', 'Access: Give access to the only Cabinetry Production Dashboard'),
  ('stores.cabinetry@aristo.in', 'Rikhi Dey', 'Store Incharge', 'Aristo Cabinetry Stores (Boards & Carcass)', 'Aristo Cabinetry Store', 'Aristo Cabinetry Store', null, 'stores', 'acStock', 'screen-3', 'Stores', 'Access: Only for cabinetry store related operations'),
  ('stores.verticals@aristo.in', 'Gagan', 'Store Incharge', 'Aristo Vertical Stores (Profiles & Hardware)', 'Aristo Vertical Store', 'Aristo Vertical Store', null, 'stores', 'avStock', 'screen-3', 'Stores', 'Access: Only for vertical store related operations'),
  ('stores.lacquering@aristo.in', 'Ramjan Ali', 'Store Incharge', 'Art of Lacquering Stores (Glass & Paints)', 'Art of Lacquering (AOL Coating)', 'Art of Lacquering (AOL / Coating)', null, 'stores', 'otherStock', 'screen-3', 'Stores', 'Access: Only for coating division related operations'),
  ('stores.incharge@aristo.in', 'Sunil Kumar', 'Store Incharge (Three Stores)', 'Three Stores Custody: Vertical, Cabinetry, Coating', 'Overall Store Incharge', 'Vertical, Cabinetry, Coating', null, 'stores', 'all', 'screen-3', 'Stores', 'Access: All three stores access'),
  ('warehouse.sup@aristo.in', 'Narendra V', 'Warehouse Supervisor', 'Central Warehouse & Inward QC Receiving Bay', 'Central Warehouse', 'Central Warehouse', null, 'warehouse', 'cwStock', 'screen-3', 'Warehouse', 'Access: Only for central warehouse related operations'),
  ('scm.manager@aristo.in', 'Vikas B', 'Assistant Supply Chain Manager', 'Supply Chain & Multi-Depot Operations', 'Supply Chain Management', 'Warehouse, Stores, and Admin', null, 'management', null, 'screen-2', 'Warehouse & SCM', 'Access: Assistant Supply Chain Manager for Warehouse, Stores, and Admin for this app'),
  ('purchase.manager@aristo.in', 'Purchase Manager', 'Purchase Manager', 'Procurement, Sourcing & Commercials', 'Procurement', 'Procurement', null, 'purchase', null, 'screen-11', 'Purchase', 'Access: Only Purchase Dashboard and Production Dashboard (view)'),
  ('asst.purchase@aristo.in', 'Asst. Purchase Manager', 'Asst. Purchase Manager', 'Vendor Sourcing & Follow-up', 'Procurement', 'Procurement', null, 'purchase', null, 'screen-11', 'Purchase', 'Access: Only Purchase Dashboard and Production Dashboard (view)'),
  ('vikas@aristo-india.com', 'Vikas B', 'Assistant Supply Chain Manager', 'Executive Plant Administration', 'Executive Administration', 'Warehouse, Stores, and Admin', null, 'management', null, 'screen-2', 'Management', 'Access: Assistant Supply Chain Manager for Warehouse, Stores, and Admin for this app')
on conflict (email) do update set
  name = excluded.name, title = excluded.title, facility = excluded.facility,
  category = excluded.category, division = excluded.division, sub_category = excluded.sub_category,
  role = excluded.role, custody_key = excluded.custody_key, landing_screen = excluded.landing_screen,
  department = excluded.department, access_note = excluded.access_note;

-- The old admin@aristo.in account is replaced by vikas@aristo-india.com
delete from public.profiles where lower(email) = 'admin@aristo.in';
