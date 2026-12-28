-- JULIO SOFTWARE PLATFORM — installation complète Supabase
-- Exécuter une seule fois dans Supabase SQL Editor (projet Production).
create extension if not exists pgcrypto;

create table if not exists public.profiles (
 id uuid primary key references auth.users(id) on delete cascade,
 full_name text not null default '', email text not null default '', phone text,
 role text not null default 'client' check (role in ('admin','client')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);

create table if not exists public.contact_requests (
 id uuid primary key default gen_random_uuid(), full_name text not null,
 email text not null, phone text, subject text, message text not null,
 status text not null default 'new' check(status in ('new','in_progress','answered','closed')),
 source text not null default 'website', ip_hash text,
 created_at timestamptz not null default now()
);
create table if not exists public.clients (
 id uuid primary key default gen_random_uuid(), user_id uuid unique references public.profiles(id) on delete set null,
 full_name text not null, email text not null, phone text, company text, address text, notes text,
 created_at timestamptz not null default now()
);
create table if not exists public.projects (
 id uuid primary key default gen_random_uuid(), client_id uuid not null references public.clients(id) on delete restrict,
 title text not null, description text, status text not null default 'pending'
 check(status in ('pending','in_progress','review','completed','cancelled')),
 progress integer not null default 0 check(progress between 0 and 100),
 start_date date, deadline date, created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table if not exists public.quotes (
 id uuid primary key default gen_random_uuid(), client_id uuid not null references public.clients(id) on delete restrict,
 project_id uuid references public.projects(id) on delete set null, quote_number text not null unique,
 description text, amount numeric(12,2) not null default 0 check(amount>=0), currency text not null default 'EUR',
 status text not null default 'draft' check(status in ('draft','sent','accepted','rejected','expired')),
 valid_until date, created_at timestamptz not null default now()
);
create table if not exists public.invoices (
 id uuid primary key default gen_random_uuid(), client_id uuid not null references public.clients(id) on delete restrict,
 project_id uuid references public.projects(id) on delete set null, quote_id uuid references public.quotes(id) on delete set null,
 invoice_number text not null unique, description text, amount numeric(12,2) not null default 0 check(amount>=0),
 currency text not null default 'EUR', status text not null default 'unpaid'
 check(status in ('unpaid','paid','overdue','cancelled')),
 issue_date date not null default current_date, due_date date, paid_at timestamptz, created_at timestamptz not null default now()
);
create table if not exists public.notifications (
 id uuid primary key default gen_random_uuid(), recipient_id uuid not null references public.profiles(id) on delete cascade,
 title text not null, message text not null, type text not null default 'info', is_read boolean not null default false,
 created_at timestamptz not null default now()
);

create or replace function public.set_updated_at() returns trigger language plpgsql set search_path='' as $$
begin new.updated_at=now(); return new; end; $$;
drop trigger if exists profiles_updated_at on public.profiles;
create trigger profiles_updated_at before update on public.profiles for each row execute function public.set_updated_at();
drop trigger if exists projects_updated_at on public.projects;
create trigger projects_updated_at before update on public.projects for each row execute function public.set_updated_at();

-- Le rôle n'est jamais modifiable depuis une session utilisateur ordinaire.
create or replace function public.protect_profile_role() returns trigger language plpgsql security invoker set search_path='' as $$
begin
 if new.role is distinct from old.role and auth.uid() is not null then raise exception 'Role changes must be performed by a database administrator'; end if;
 return new;
end; $$;
drop trigger if exists protect_profile_role_trigger on public.profiles;
create trigger protect_profile_role_trigger before update of role on public.profiles for each row execute function public.protect_profile_role();

create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.profiles(id,full_name,email) values(new.id,coalesce(new.raw_user_meta_data->>'full_name',''),coalesce(new.email,'')) on conflict(id) do nothing;
 return new;
end; $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

create or replace function public.is_admin() returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.profiles p where p.id=(select auth.uid()) and p.role='admin');
$$;
revoke all on function public.is_admin() from public;
grant execute on function public.is_admin() to authenticated;

create index if not exists idx_contacts_created on public.contact_requests(created_at desc);
create index if not exists idx_contacts_status on public.contact_requests(status);
create index if not exists idx_clients_user on public.clients(user_id);
create index if not exists idx_projects_client on public.projects(client_id);
create index if not exists idx_quotes_client on public.quotes(client_id);
create index if not exists idx_invoices_client on public.invoices(client_id);
create index if not exists idx_notifications_user on public.notifications(recipient_id,created_at desc);

alter table public.profiles enable row level security;
alter table public.contact_requests enable row level security;
alter table public.clients enable row level security;
alter table public.projects enable row level security;
alter table public.quotes enable row level security;
alter table public.invoices enable row level security;
alter table public.notifications enable row level security;

-- Policies réinitialisées sans ouvrir les tables à anon.
drop policy if exists profiles_select_self_admin on public.profiles;
create policy profiles_select_self_admin on public.profiles for select to authenticated using(id=(select auth.uid()) or (select public.is_admin()));
drop policy if exists profiles_update_self_admin on public.profiles;
create policy profiles_update_self_admin on public.profiles for update to authenticated using(id=(select auth.uid()) or (select public.is_admin())) with check(id=(select auth.uid()) or (select public.is_admin()));

drop policy if exists contacts_admin_all on public.contact_requests;
create policy contacts_admin_all on public.contact_requests for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

drop policy if exists clients_read_own_admin on public.clients;
create policy clients_read_own_admin on public.clients for select to authenticated using(user_id=(select auth.uid()) or (select public.is_admin()));
drop policy if exists clients_admin_all on public.clients;
create policy clients_admin_all on public.clients for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

drop policy if exists projects_read_own_admin on public.projects;
create policy projects_read_own_admin on public.projects for select to authenticated using((select public.is_admin()) or exists(select 1 from public.clients c where c.id=projects.client_id and c.user_id=(select auth.uid())));
drop policy if exists projects_admin_all on public.projects;
create policy projects_admin_all on public.projects for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

drop policy if exists quotes_read_own_admin on public.quotes;
create policy quotes_read_own_admin on public.quotes for select to authenticated using((select public.is_admin()) or exists(select 1 from public.clients c where c.id=quotes.client_id and c.user_id=(select auth.uid())));
drop policy if exists quotes_admin_all on public.quotes;
create policy quotes_admin_all on public.quotes for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

drop policy if exists invoices_read_own_admin on public.invoices;
create policy invoices_read_own_admin on public.invoices for select to authenticated using((select public.is_admin()) or exists(select 1 from public.clients c where c.id=invoices.client_id and c.user_id=(select auth.uid())));
drop policy if exists invoices_admin_all on public.invoices;
create policy invoices_admin_all on public.invoices for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

drop policy if exists notifications_read_own_admin on public.notifications;
create policy notifications_read_own_admin on public.notifications for select to authenticated using(recipient_id=(select auth.uid()) or (select public.is_admin()));
drop policy if exists notifications_update_own on public.notifications;
create policy notifications_update_own on public.notifications for update to authenticated using(recipient_id=(select auth.uid())) with check(recipient_id=(select auth.uid()));
drop policy if exists notifications_admin_all on public.notifications;
create policy notifications_admin_all on public.notifications for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));

-- IMPORTANT : les visiteurs n'ont aucun accès SQL direct aux demandes.
-- Le backend FastAPI valide les champs puis insère avec la clé service_role gardée secrète.
-- Après création du compte admin via Supabase Auth, promouvoir son profil dans SQL Editor :
-- update public.profiles set role='admin' where email='VOTRE_EMAIL_ADMIN';
