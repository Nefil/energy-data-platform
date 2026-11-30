select hour_start_utc, technology, snapshot_id, generation_mwh,
	   (hour_start_utc at time zone 'Europe/Warsaw')::date as date_key,
	   {{ clock_key('hour_start_utc') }} as time_key
from {{ ref('int_production') }}