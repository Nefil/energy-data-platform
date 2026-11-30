-- Parametr psql: -v day=2025-01-15. Wynik: jeden wiersz dla każdej oczekiwanej godziny UTC.
WITH scope AS (
	SELECT :'day'::date AS day, 'https://api.raporty.pse.pl/api/kse-load'::text AS source
), hours AS (
	SELECT s.*, g.hour_start
	FROM scope s CROSS JOIN LATERAL generate_series(
		s.day::timestamp AT TIME ZONE 'Europe/Warsaw',
		((s.day + 1)::timestamp AT TIME ZONE 'Europe/Warsaw') - interval '1 hour',
		interval '1 hour') AS g(hour_start)
), report AS (
	SELECT h.hour_start, q.valid_intervals, q.peak_mw, m.consumption_mwh, m.generation_mwh,
		   m.renewable_mwh, m.renewable_share, m.price_eur_mwh, m.difference_mwh, m.demand_jump,
		   d.consumption_mwh AS daily_mwh, d.peak_mw AS daily_peak_mw,
		   (q.valid_intervals = 4 AND q.consumption_mwh IS NOT NULL AND q.peak_mw IS NOT NULL
			AND m.consumption_mwh = q.consumption_mwh AND m.price_eur_mwh IS NOT NULL
			AND m.renewable_mwh BETWEEN 0 AND m.generation_mwh
			AND m.difference_mwh = m.generation_mwh - m.consumption_mwh
			AND m.renewable_share IS NOT DISTINCT FROM m.renewable_mwh / nullif(m.generation_mwh, 0)
		   ) AS hour_ok
	FROM hours h
	LEFT JOIN analytics.fact_energy_hourly q ON q.hour_start_utc=h.hour_start
		AND q.business_date=h.day AND q.source=h.source
	LEFT JOIN analytics.pl_market_report m ON m.hour_start_utc=h.hour_start
	LEFT JOIN analytics.fact_energy_daily d ON d.business_date=h.day AND d.source=h.source
)
SELECT hour_start AT TIME ZONE 'UTC' AS hour_start_utc, valid_intervals, peak_mw, consumption_mwh,
	   generation_mwh, renewable_mwh, renewable_share, price_eur_mwh, difference_mwh, demand_jump,
	   daily_mwh, daily_peak_mw,
	   (hour_ok AND daily_mwh = sum(consumption_mwh) OVER ()
				AND daily_peak_mw = max(peak_mw) OVER ()) IS TRUE AS report_ok
FROM report ORDER BY hour_start;
