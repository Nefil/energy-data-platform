{{ config(materialized='view') }}
with demand as (
	select date_trunc('hour',start_utc,'UTC') as hour_start_utc,
		   case when count(*)=4 then sum(consumption_mwh) end as consumption_mwh
	from {{ ref('fact_energy_load') }} where source='https://api.raporty.pse.pl/api/kse-load' group by 1
), generation as (
	select hour_start_utc,sum(generation_mwh) as generation_mwh,
		   sum(case when is_renewable then generation_mwh else 0 end) as renewable_mwh
	from {{ ref('fact_energy_production') }} join {{ ref('dim_energy_source') }} using(technology) group by 1
)
select hour_start_utc,consumption_mwh,generation_mwh,renewable_mwh,
	   renewable_mwh/nullif(generation_mwh,0) as renewable_share,price_eur_mwh
from demand full join {{ ref('fact_energy_prices') }} using(hour_start_utc)
full join generation using(hour_start_utc)