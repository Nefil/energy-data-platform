CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS etl;
CREATE TABLE IF NOT EXISTS etl.pipeline_runs (
	run_id uuid PRIMARY KEY,
	pipeline_name text NOT NULL,
	business_date date NOT NULL,
	started_at timestamptz NOT NULL DEFAULT clock_timestamp(),
	finished_at timestamptz,
	status text NOT NULL DEFAULT 'running' CHECK (status IN ('running','success','incomplete','failed')),
	records_extracted integer NOT NULL DEFAULT 0 CHECK (records_extracted >= 0),
	records_loaded integer NOT NULL DEFAULT 0 CHECK (records_loaded >= 0),
	records_rejected integer NOT NULL DEFAULT 0 CHECK (records_rejected >= 0),
	error_message text,
	CHECK ((status = 'running') = (finished_at IS NULL))
);
CREATE INDEX IF NOT EXISTS pipeline_runs_day ON etl.pipeline_runs (business_date, started_at DESC);
CREATE TABLE IF NOT EXISTS raw.energy_observations (
	id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
	source text NOT NULL,
	business_date date NOT NULL,
	external_id text,
	payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
	fetched_at timestamptz NOT NULL,
	UNIQUE (source, business_date, payload)
);
ALTER TABLE raw.energy_observations
	ADD COLUMN IF NOT EXISTS last_seen_at timestamptz,
	ADD COLUMN IF NOT EXISTS last_position bigint NOT NULL DEFAULT 0;
