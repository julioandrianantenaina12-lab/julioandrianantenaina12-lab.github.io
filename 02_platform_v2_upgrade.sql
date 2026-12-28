-- JULIO SOFTWARE PLATFORM V2 — migration idempotente après 01_install.sql
-- Exécuter dans Supabase SQL Editor. Ne modifie aucun rôle existant.
alter table public.profiles add column if not exists phone text;
alter table public.profiles add column if not exists company text;
alter table public.profiles add column if not exists language text not null default 'fr' check (language in ('fr','en'));
alter table public.profiles add column if not exists country_code text;
alter table public.profiles add column if not exists timezone text;
alter table public.profiles add column if not exists terms_accepted_at timestamptz;
alter table public.profiles add column if not exists terms_version text;
alter table public.contact_requests add column if not exists user_id uuid references public.profiles(id) on delete set null;
alter table public.clients add column if not exists country text;
alter table public.clients add column if not exists preferred_language text not null default 'fr';
create table if not exists public.project_updates (
 id uuid primary key default gen_random_uuid(), project_id uuid not null references public.projects(id) on delete cascade,
 client_id uuid not null references public.clients(id) on delete cascade, title text not null, message text not null,
 visible_to_client boolean not null default true, created_at timestamptz not null default now()
);
create table if not exists public.privacy_requests (
 id uuid primary key default gen_random_uuid(), user_id uuid not null references public.profiles(id) on delete cascade,
 request_type text not null check(request_type in ('access','rectification','deletion')), details text,
 status text not null default 'received' check(status in ('received','processing','completed','rejected')),
 created_at timestamptz not null default now(), resolved_at timestamptz
);
create index if not exists idx_contact_user on public.contact_requests(user_id,created_at desc);
create index if not exists idx_project_updates_client on public.project_updates(client_id,created_at desc);
create index if not exists idx_privacy_user on public.privacy_requests(user_id,created_at desc);
alter table public.project_updates enable row level security;
alter table public.privacy_requests enable row level security;
drop policy if exists project_updates_read_own_admin on public.project_updates;
create policy project_updates_read_own_admin on public.project_updates for select to authenticated using((select public.is_admin()) or exists(select 1 from public.clients c where c.id=project_updates.client_id and c.user_id=(select auth.uid())));
drop policy if exists project_updates_admin_all on public.project_updates;
create policy project_updates_admin_all on public.project_updates for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));
drop policy if exists privacy_requests_read_own_admin on public.privacy_requests;
create policy privacy_requests_read_own_admin on public.privacy_requests for select to authenticated using(user_id=(select auth.uid()) or (select public.is_admin()));
drop policy if exists privacy_requests_insert_own on public.privacy_requests;
create policy privacy_requests_insert_own on public.privacy_requests for insert to authenticated with check(user_id=(select auth.uid()));
drop policy if exists privacy_requests_admin_update on public.privacy_requests;
create policy privacy_requests_admin_update on public.privacy_requests for update to authenticated using((select public.is_admin())) with check((select public.is_admin()));
drop policy if exists contact_requests_read_own_admin on public.contact_requests;
create policy contact_requests_read_own_admin on public.contact_requests for select to authenticated using(user_id=(select auth.uid()) or (select public.is_admin()));
-- Les rôles ne doivent jamais être assignés par le formulaire public. Promouvoir le compte propriétaire séparément :
-- update public.profiles set role='admin' where email='VOTRE_EMAIL_ADMIN';

-- Capture l'acceptation des conditions lors de la création du compte (pas de rôle reçu du navigateur).
create or replace function public.handle_new_user() returns trigger language plpgsql security definer set search_path='' as $$
begin
 insert into public.profiles(id,full_name,email,terms_accepted_at,terms_version)
 values(new.id,coalesce(new.raw_user_meta_data->>'full_name',new.raw_user_meta_data->>'name',''),lower(coalesce(new.email,'')),
 case when new.raw_user_meta_data->>'accepted_terms'='true' then now() else null end,
 case when new.raw_user_meta_data->>'accepted_terms'='true' then '2026-12-21' else null end)
 on conflict(id) do nothing;
 return new;
end; $$;

-- Les utilisateurs peuvent modifier leur profil, mais jamais son identifiant, son rôle, son e-mail d'authentification ou les preuves de consentement.
create or replace function public.protect_profile_sensitive_fields() returns trigger language plpgsql security invoker set search_path='' as $$
begin
 if auth.uid() is not null then
   if new.id is distinct from old.id or new.role is distinct from old.role or new.email is distinct from old.email
      or new.terms_accepted_at is distinct from old.terms_accepted_at or new.terms_version is distinct from old.terms_version
      or new.created_at is distinct from old.created_at then
      raise exception 'Sensitive profile fields cannot be changed by the account owner';
   end if;
 end if;
 return new;
end; $$;
drop trigger if exists protect_profile_sensitive_fields_trigger on public.profiles;
create trigger protect_profile_sensitive_fields_trigger before update on public.profiles for each row execute function public.protect_profile_sensitive_fields();
-- Les notifications sont mises à jour via l'API serveur afin que le client ne puisse modifier que le marqueur de lecture.
drop policy if exists notifications_update_own on public.notifications;


-- Documents privés des clients. Tous les accès passent par l'API avec service_role ; aucun accès public au bucket.
create table if not exists public.client_documents (
 id uuid primary key default gen_random_uuid(),
 client_id uuid not null references public.clients(id) on delete cascade,
 file_name text not null, storage_path text not null unique, mime_type text not null,
 file_size bigint not null check(file_size between 1 and 10485760),
 created_at timestamptz not null default now()
);
create index if not exists idx_client_documents_client on public.client_documents(client_id,created_at desc);
alter table public.client_documents enable row level security;
drop policy if exists client_documents_read_own_admin on public.client_documents;
create policy client_documents_read_own_admin on public.client_documents for select to authenticated using((select public.is_admin()) or exists(select 1 from public.clients c where c.id=client_documents.client_id and c.user_id=(select auth.uid())));
drop policy if exists client_documents_admin_all on public.client_documents;
create policy client_documents_admin_all on public.client_documents for all to authenticated using((select public.is_admin())) with check((select public.is_admin()));
insert into storage.buckets (id,name,public,file_size_limit,allowed_mime_types)
values ('client-documents','client-documents',false,10485760,array['application/pdf','image/png','image/jpeg','application/vnd.openxmlformats-officedocument.wordprocessingml.document','application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'])
on conflict (id) do update set public=false,file_size_limit=10485760,allowed_mime_types=excluded.allowed_mime_types;
