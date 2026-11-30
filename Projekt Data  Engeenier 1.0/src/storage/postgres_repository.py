from sqlalchemy import bindparam, text
from sqlalchemy.dialects.postgresql import JSONB


INSERT_RAW = text('''
    INSERT INTO raw.energy_observations (source, business_date, external_id, payload, fetched_at, last_seen_at, last_position)
    SELECT :source, :day, record->>'dtime_utc', record, :fetched_at, :fetched_at, max(pos)
    FROM jsonb_array_elements(:records) WITH ORDINALITY AS batch(record,pos) GROUP BY record
    ON CONFLICT (source, business_date, payload) DO NOTHING
    RETURNING id
''').bindparams(bindparam('records', type_=JSONB))


def read_day(conn, source, day):
    return conn.execute(text('SELECT payload FROM raw.energy_observations WHERE source=:source AND business_date=:day ORDER BY COALESCE(last_seen_at,fetched_at),last_position,id'), {"source": source, "day": day}).scalars().all()


def save_day(engine, source, day, records, fetched_at):
    with engine.begin() as conn:
        inserted = conn.execute(INSERT_RAW, {'source': source, 'day': day, 'records': records,
                                            'fetched_at': fetched_at})
        conn.execute(text('UPDATE raw.energy_observations r SET last_seen_at=:fetched_at,last_position=b.pos FROM (SELECT record,max(pos) AS pos FROM jsonb_array_elements(:records) WITH ORDINALITY AS e(record,pos) GROUP BY record) b WHERE r.source=:source AND r.business_date=:day AND r.payload=b.record AND (COALESCE(r.last_seen_at,r.fetched_at),r.last_position) < (:fetched_at,b.pos)').bindparams(bindparam("records", type_=JSONB)), {"source": source, "day": day, "records": records, "fetched_at": fetched_at})
        return len(inserted.all())
