CREATE TABLE IF NOT EXISTS people(
 id text PRIMARY KEY, role text NOT NULL, name text NOT NULL, phone text UNIQUE,
 language text DEFAULT 'English', profile jsonb NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS cases(
 id text PRIMARY KEY, customer text REFERENCES people, data jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS events(
 seq bigserial PRIMARY KEY, case_id text REFERENCES cases, stamp bigint, actor text, title text, detail text);
CREATE TABLE IF NOT EXISTS receipts(
 actor text, event text, case_id text, PRIMARY KEY(actor,event));
CREATE TABLE IF NOT EXISTS slots(
 provider text, starts bigint, case_id text UNIQUE REFERENCES cases, PRIMARY KEY(provider,starts));
CREATE TABLE IF NOT EXISTS jobs(
 id bigserial PRIMARY KEY, case_id text REFERENCES cases, kind text, due bigint,
 ref text UNIQUE, state text DEFAULT 'queued', attempts int DEFAULT 0, note text DEFAULT '');
CREATE INDEX IF NOT EXISTS due_jobs ON jobs(state,due);
