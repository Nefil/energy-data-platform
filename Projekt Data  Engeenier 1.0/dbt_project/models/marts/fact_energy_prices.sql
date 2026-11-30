select 'PL'::text as bidding_zone, hour_start_utc, business_date as date_key,
	   {{ clock_key('hour_start_utc') }} as time_key, price_eur_mwh, snapshot_id
from {{ ref('stg_market') }}