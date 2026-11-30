with published as (
	select distinct snapshot_id from {{ ref('stg_market') }}
), samples as (
	select s.id, to_timestamp(t.epoch::bigint) as ts, t.pos,
		   lead(t.epoch::bigint) over (partition by s.id order by t.pos) - t.epoch::bigint as duration,
		   t.epoch::bigint - lag(t.epoch::bigint) over (partition by s.id order by t.pos) as prior_duration
	from published p join {{ source('raw','market_snapshots') }} s on s.id=p.snapshot_id
	cross join lateral jsonb_array_elements_text(s.power->'unix_seconds') with ordinality t(epoch,pos)
), series as (
	select s.id, lower(trim(item->>'name')) as label, item->'data' as vals
	from published p join {{ source('raw','market_snapshots') }} s on s.id=p.snapshot_id
	cross join lateral jsonb_array_elements(s.power->'production_types') item
)
select m.hour_start_utc, m.snapshot_id, coalesce(n.technology,v.label) as technology,
	   sum((v.vals->>((t.pos-1)::int))::numeric * coalesce(t.duration,t.prior_duration) / 3600) as generation_mwh
from {{ ref('stg_market') }} m join samples t on t.id=m.snapshot_id
	and t.ts >= m.hour_start_utc and t.ts < m.hour_start_utc + interval '1 hour'
join series v on v.id=t.id left join {{ ref('technology_names') }} n on n.label=v.label
where n.category is distinct from 'auxiliary'
group by 1,2,3