select 'load' as fact from {{ ref('fact_energy_load') }} group by source,start_utc having count(*)<>1
union all select 'price' from {{ ref('fact_energy_prices') }} group by bidding_zone,hour_start_utc having count(*)<>1
union all select 'production' from {{ ref('fact_energy_production') }} group by technology,hour_start_utc having count(*)<>1