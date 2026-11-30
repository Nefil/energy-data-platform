import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timezone

import requests
from sqlalchemy import bindparam, create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import SQLAlchemyError

from src.ingestion.api_client import open_session
from src.storage.config import postgres_url
from src.storage.run_history import track_run
from src.transformation.market_day import bounds, market_rows

BASE = 'https://api.energy-charts.info/'


def fetch_market(day):
    start, stop = bounds(day)
    params = {k: datetime.fromtimestamp(v, timezone.utc).isoformat() for k, v in [('start', start), ('end', stop)]}
    documents = []
    with open_session() as session:
        for path, area in [('public_power', {'country': 'pl'}), ('price', {'bzn': 'PL'})]:
            response = session.get(BASE + path, params={**area, **params}, timeout=(5, 30))
            response.raise_for_status()
            doc = response.json()
            if not isinstance(doc, dict):
                raise ValueError(f'Niepoprawna odpowiedź {path}.')
            documents.append(doc)
    return documents


def store_snapshot(engine, day, power, price):
    fingerprint = hashlib.sha256(json.dumps([power, price], sort_keys=True, allow_nan=False).encode()).hexdigest()
    stmt = text('''INSERT INTO raw.market_snapshots (business_date, power, price, fingerprint)
        VALUES (:day,:power,:price,:hash) ON CONFLICT (business_date,fingerprint)
        DO UPDATE SET fetched_at=clock_timestamp()''').bindparams(bindparam('power', type_=JSONB),
                                                                  bindparam('price', type_=JSONB))
    with engine.begin() as conn:
        conn.execute(stmt, {'day': day, 'power': power, 'price': price, 'hash': fingerprint})


def publish_market(engine, day):
    with engine.begin() as conn:
        conn.execute(text('SELECT pg_advisory_xact_lock(1327, hashtext(:key))'), {'key': day.isoformat()})
        snap = conn.execute(text('''SELECT id,power,price FROM raw.market_snapshots WHERE business_date=:day
            ORDER BY fetched_at DESC,id DESC LIMIT 1'''), {'day': day}).mappings().one_or_none()
        if snap is None:
            raise ValueError('Brak zapisanego zestawu rynku.')
        rows = market_rows(day, snap['power'], snap['price'])
        stmt = text('''INSERT INTO analytics.pl_market_hour AS f
            (hour_start_utc,business_date,snapshot_id,generation_mwh,renewable_mwh,price_eur_mwh)
            VALUES (:hour,:day,:id,:generation,:renewable,:price) ON CONFLICT (hour_start_utc)
            DO UPDATE SET snapshot_id=excluded.snapshot_id, generation_mwh=excluded.generation_mwh,
            renewable_mwh=excluded.renewable_mwh, price_eur_mwh=excluded.price_eur_mwh
            WHERE (f.snapshot_id,f.generation_mwh,f.renewable_mwh,f.price_eur_mwh)
               IS DISTINCT FROM (excluded.snapshot_id,excluded.generation_mwh,excluded.renewable_mwh,excluded.price_eur_mwh)
            RETURNING hour_start_utc''')
        return sum(len(conn.execute(stmt, {**row, 'id': snap['id'], 'day': day}).all()) for row in rows)


def main():
    parser = argparse.ArgumentParser(description='Rynek polski Energy-Charts.')
    parser.add_argument('day', type=date.fromisoformat)
    parser.add_argument('--replay', action='store_true')
    args = parser.parse_args()
    engine = create_engine(postgres_url(), hide_parameters=True, connect_args={'connect_timeout': 5})
    try:
        with track_run(engine, 'market_replay' if args.replay else 'market', args.day) as run:
            if not args.replay:
                docs = fetch_market(args.day)
                run.extracted = len(docs)
                store_snapshot(engine, args.day, *docs)
            run.loaded = publish_market(engine, args.day)
    except (ValueError, KeyError, TypeError, requests.RequestException, SQLAlchemyError) as exc:
        print(f'Błąd rynku: {exc}', file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(json.dumps({'business_date': args.day.isoformat(), 'hours_written': run.loaded}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
