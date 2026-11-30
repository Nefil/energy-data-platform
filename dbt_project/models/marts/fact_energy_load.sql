select source, start_utc, (start_utc at time zone 'Europe/Warsaw')::date as date_key,
	   {{ clock_key('start_utc') }} as time_key, load_mw, load_mw/4 as consumption_mwh
from {{ ref('stg_load') }}