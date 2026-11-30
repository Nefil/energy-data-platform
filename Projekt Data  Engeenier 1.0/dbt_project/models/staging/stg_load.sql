select source, end_utc - interval '15 minutes' as start_utc, load_mw
from {{ source('analytics', 'fact_load_quarter') }}