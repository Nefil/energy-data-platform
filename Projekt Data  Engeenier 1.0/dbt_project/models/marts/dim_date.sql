with days as (
  select (start_utc at time zone 'Europe/Warsaw')::date as d from {{ ref('stg_load') }}
  union all select business_date from {{ ref('stg_market') }}
), bounds as (select min(d) as lo, max(d) as hi from days)
select lo+i as date_key, extract(year from lo+i)::int as year_no,
	   extract(month from lo+i)::int as month_no, extract(isodow from lo+i)::int as weekday_no,
	   extract(isodow from lo+i) >= 6 as is_weekend
from bounds cross join lateral generate_series(0,hi-lo) i