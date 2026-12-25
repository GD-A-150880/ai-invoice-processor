-- Run once in Supabase SQL Editor (adds what the web app needs)
alter table invoices add column if not exists reviewed boolean not null default false;  -- true when a person approved or rejected it
alter table invoices add column if not exists source text not null default 'upload';  -- upload | email
alter table invoices add column if not exists sender text;                            -- who emailed it
