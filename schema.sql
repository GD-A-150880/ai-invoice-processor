-- Run once in Supabase: SQL Editor -> New query -> paste -> Run
create table if not exists invoices (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  status text not null,                 -- approved | needs_review
  issues jsonb not null default '[]',
  vendor_name text,
  vendor_email text,
  invoice_number text,
  invoice_date text,                    -- kept as text so an unreadable date is saved and flagged, not rejected
  due_date text,
  currency text,
  subtotal numeric,
  tax numeric,
  total numeric,
  line_items jsonb not null default '[]',
  uncertain_fields jsonb not null default '[]',
  file_name text,
  file_path text,                       -- where the original file is stored
  sheet_synced boolean not null default false
);

grant all on table invoices to service_role;

-- Private storage for the original PDFs and photos
insert into storage.buckets (id, name, public) values ('invoices', 'invoices', false)
on conflict (id) do nothing;
