-- 0001_init.sql
-- Sprint 1 foundation schema: identity, projects, jurisdictions, datasets, audit.
-- Requires: postgis, vector extensions enabled (see docs/DEVELOPMENT.md).

create extension if not exists "uuid-ossp";
create extension if not exists postgis;
create extension if not exists vector;

-- ===== Identity =====

create table organizations (
  id uuid primary key default uuid_generate_v4(),
  name text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- Mirrors auth.users (Supabase-managed); this table holds app-level profile data.
create table user_profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  locale text not null default 'fa',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table organization_members (
  organization_id uuid not null references organizations(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('owner', 'admin', 'member')),
  created_at timestamptz not null default now(),
  primary key (organization_id, user_id)
);

-- ===== Jurisdiction (abstracted, see ADR-0005) =====

create table jurisdictions (
  id uuid primary key default uuid_generate_v4(),
  country_code text not null,
  name text not null,
  regulatory_framework jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

-- ===== Projects =====

create table projects (
  id uuid primary key default uuid_generate_v4(),
  organization_id uuid not null references organizations(id) on delete cascade,
  jurisdiction_id uuid references jurisdictions(id),
  name text not null,
  description text,
  stage text not null default 'prospect'
    check (stage in (
      'prospect','reconnaissance','geological_evidence','exploration_target',
      'drill_target','mineralized_body_model','resource_definition',
      'mining_study','development_decision'
    )),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  created_by uuid references auth.users(id)
);

create table project_members (
  project_id uuid not null references projects(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role text not null check (role in ('owner', 'editor', 'viewer')),
  created_at timestamptz not null default now(),
  primary key (project_id, user_id)
);

-- Project maturity map: per-domain confidence (see docs/ARCHITECTURE.md)
create table project_maturity (
  project_id uuid not null references projects(id) on delete cascade,
  domain text not null, -- e.g. geology, geochemistry, geophysics, structure, drilling, model, resource
  maturity text not null check (maturity in ('not_established','low','medium','high')),
  updated_at timestamptz not null default now(),
  primary key (project_id, domain)
);

-- ===== Ingestion (raw data, never overwritten) =====

create table datasets (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  name text not null,
  source text,
  format text not null,
  crs text,
  storage_path text not null, -- Supabase Storage object path
  version int not null default 1,
  processing_history jsonb not null default '[]'::jsonb,
  uploaded_by uuid references auth.users(id),
  created_at timestamptz not null default now()
);

create table documents (
  id uuid primary key default uuid_generate_v4(),
  project_id uuid not null references projects(id) on delete cascade,
  title text,
  storage_path text not null,
  format text not null,
  extraction_status text not null default 'pending'
    check (extraction_status in ('pending','processing','done','failed')),
  uploaded_by uuid references auth.users(id),
  created_at timestamptz not null default now()
);

-- ===== Audit =====

create table audit_logs (
  id uuid primary key default uuid_generate_v4(),
  organization_id uuid references organizations(id),
  project_id uuid references projects(id),
  user_id uuid references auth.users(id),
  action text not null,
  entity_type text,
  entity_id uuid,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

-- ===== Indexes =====

create index idx_projects_org on projects(organization_id);
create index idx_project_members_user on project_members(user_id);
create index idx_datasets_project on datasets(project_id);
create index idx_documents_project on documents(project_id);
create index idx_audit_logs_project on audit_logs(project_id);

-- ===== Row Level Security =====

alter table organizations enable row level security;
alter table organization_members enable row level security;
alter table projects enable row level security;
alter table project_members enable row level security;
alter table project_maturity enable row level security;
alter table datasets enable row level security;
alter table documents enable row level security;
alter table audit_logs enable row level security;

create policy org_select on organizations for select
  using (id in (select organization_id from organization_members where user_id = auth.uid()));

create policy org_members_select on organization_members for select
  using (user_id = auth.uid() or organization_id in (
    select organization_id from organization_members where user_id = auth.uid()
  ));

create policy project_select on projects for select
  using (id in (select project_id from project_members where user_id = auth.uid())
    or organization_id in (select organization_id from organization_members where user_id = auth.uid() and role in ('owner','admin')));

create policy project_members_select on project_members for select
  using (user_id = auth.uid() or project_id in (
    select project_id from project_members where user_id = auth.uid()
  ));

create policy project_maturity_select on project_maturity for select
  using (project_id in (select project_id from project_members where user_id = auth.uid()));

create policy datasets_select on datasets for select
  using (project_id in (select project_id from project_members where user_id = auth.uid()));

create policy documents_select on documents for select
  using (project_id in (select project_id from project_members where user_id = auth.uid()));

create policy audit_logs_select on audit_logs for select
  using (project_id in (select project_id from project_members where user_id = auth.uid()));

-- Write policies (insert/update/delete) are scoped to editor/owner roles;
-- added in the Sprint 1 API-layer migration once role-check helper functions exist,
-- to avoid duplicating logic between here and app-layer checks. Tracked in ROADMAP.md Sprint 1.
