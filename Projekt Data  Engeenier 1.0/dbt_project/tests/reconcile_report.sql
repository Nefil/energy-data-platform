select coalesce(r.hour_start_utc,w.hour_start_utc) as mismatch
from {{ source('analytics','pl_market_report') }} r full join {{ ref('report_market_hour') }} w using(hour_start_utc)
where r.hour_start_utc is null or w.hour_start_utc is null
   or (r.consumption_mwh,r.price_eur_mwh,round(r.generation_mwh,8),round(r.renewable_mwh,8))
	  is distinct from (w.consumption_mwh,w.price_eur_mwh,round(w.generation_mwh,8),round(w.renewable_mwh,8))