select hour_start_utc, business_date, snapshot_id, price_eur_mwh, generation_mwh, renewable_mwh
from {{ source('analytics', 'pl_market_hour') }}