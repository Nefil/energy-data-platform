CREATE SCHEMA IF NOT EXISTS analytics;
CREATE TABLE IF NOT EXISTS analytics.fact_load_quarter (
	source text NOT NULL,
	business_date date NOT NULL,
	end_utc timestamptz NOT NULL,
	load_mw numeric NOT NULL CHECK (load_mw >= 0),
	PRIMARY KEY (source, end_utc)
);
CREATE INDEX IF NOT EXISTS fact_load_quarter_day ON analytics.fact_load_quarter (source, business_date);

CREATE OR REPLACE VIEW analytics.fact_energy_hourly AS
SELECT source, business_date,
	   date_trunc('hour', end_utc - interval '15 minutes', 'UTC') AS hour_start_utc,
	   count(*) AS valid_intervals,
	   CASE WHEN count(*) = 4 THEN sum(load_mw) / 4 END AS consumption_mwh,
	   CASE WHEN count(*) = 4 THEN max(load_mw) END AS peak_mw
FROM analytics.fact_load_quarter
GROUP BY 1, 2, 3;

CREATE OR REPLACE VIEW analytics.fact_energy_daily AS
WITH days AS (
	SELECT source, business_date, count(*) AS valid_intervals,
		   sum(load_mw) / 4 AS energy, max(load_mw) AS peak,
		   extract(epoch FROM (((business_date + 1)::timestamp AT TIME ZONE 'Europe/Warsaw')
							 - (business_date::timestamp AT TIME ZONE 'Europe/Warsaw'))) / 900 AS expected_intervals
	FROM analytics.fact_load_quarter GROUP BY source, business_date
)
SELECT source, business_date, valid_intervals, expected_intervals,
	   CASE WHEN valid_intervals = expected_intervals THEN energy END AS consumption_mwh,
	   CASE WHEN valid_intervals = expected_intervals THEN peak END AS peak_mw
FROM days;

CREATE SCHEMA IF NOT EXISTS raw;
CREATE TABLE IF NOT EXISTS raw.market_snapshots (
	id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
	business_date date NOT NULL,
	fetched_at timestamptz NOT NULL DEFAULT clock_timestamp(),
	power jsonb NOT NULL,
	price jsonb NOT NULL,
	fingerprint text NOT NULL,
	UNIQUE (business_date, fingerprint)
);
CREATE TABLE IF NOT EXISTS analytics.pl_market_hour (
	hour_start_utc timestamptz PRIMARY KEY,
	business_date date NOT NULL,
	snapshot_id bigint NOT NULL REFERENCES raw.market_snapshots,
	generation_mwh numeric NOT NULL CHECK (generation_mwh >= 0),
	renewable_mwh numeric NOT NULL CHECK (renewable_mwh BETWEEN 0 AND generation_mwh),
	price_eur_mwh numeric NOT NULL
);
CREATE OR REPLACE VIEW analytics.pl_market_report AS
WITH demand AS (
	SELECT hour_start_utc, consumption_mwh,
		   lag(consumption_mwh) OVER w AS prior_mwh, lag(hour_start_utc) OVER w AS prior_hour
	FROM analytics.fact_energy_hourly WHERE source = 'https://api.raporty.pse.pl/api/kse-load'
	WINDOW w AS (ORDER BY hour_start_utc)
)
SELECT coalesce(m.hour_start_utc,d.hour_start_utc) AS hour_start_utc,
	   m.generation_mwh, m.renewable_mwh, m.renewable_mwh / nullif(m.generation_mwh,0) AS renewable_share,
	   m.price_eur_mwh, d.consumption_mwh, m.generation_mwh - d.consumption_mwh AS difference_mwh,
	   CASE WHEN d.hour_start_utc = d.prior_hour + interval '1 hour' AND d.prior_mwh > 0
			THEN abs(d.consumption_mwh - d.prior_mwh) >= 0.20 * d.prior_mwh END AS demand_jump
FROM analytics.pl_market_hour m FULL JOIN demand d USING (hour_start_utc);

