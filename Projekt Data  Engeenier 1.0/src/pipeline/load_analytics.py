import argparse
import json
import sys
from datetime import date

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from src.ingestion.api_client import ENDPOINT
from src.storage.config import postgres_url
from src.storage.postgres_repository import read_day
from src.storage.run_history import track_run
from src.transformation.load_day import validate_day


def publish_day(engine, day, source=ENDPOINT):
    scope = {'source': source, 'day': day}
    with engine.begin() as conn:
        conn.execute(text('SELECT pg_advisory_xact_lock(hashtext(:source), hashtext(:key))'),
                     {'source': source, 'key': day.isoformat()})
        rows = read_day(conn, source, day)
        expected, valid, rejected, superseded = validate_day(day, rows)
        removed = conn.execute(text('''DELETE FROM analytics.fact_load_quarter
            WHERE source=:source AND business_date=:day
            AND NOT (end_utc = ANY(CAST(:ends AS timestamptz[])))'''),
            {**scope, 'ends': list(valid)}).rowcount
        loaded = 0
        if valid:
            changed = conn.execute(text('''INSERT INTO analytics.fact_load_quarter AS f
                (source, business_date, end_utc, load_mw)
                SELECT :source, :day, e, mw FROM unnest(CAST(:ends AS timestamptz[]),
                    CAST(:loads AS numeric[])) AS batch(e, mw)
                ON CONFLICT (source, end_utc) DO UPDATE SET load_mw=excluded.load_mw
                WHERE f.load_mw IS DISTINCT FROM excluded.load_mw RETURNING end_utc'''),
                {**scope, 'ends': list(valid), 'loads': list(valid.values())})
            loaded = len(changed.all())
    return {'business_date': day.isoformat(), 'valid_intervals': len(valid),
            'expected_intervals': len(expected), 'records_removed': removed,
            'records_extracted': len(valid) + sum(rejected.values()) + superseded,
            'records_loaded': loaded,
            'rejections': dict(rejected), 'complete': len(valid) == len(expected)}


def main():
    parser = argparse.ArgumentParser(description='Opublikuj dzień PSE z raw do analytics.')
    parser.add_argument('day', type=date.fromisoformat)
    day = parser.parse_args().day
    engine = create_engine(postgres_url(), hide_parameters=True, connect_args={'connect_timeout': 5})
    try:
        with track_run(engine, 'load_analytics', day) as counts:
            result = publish_day(engine, day)
            counts.extracted = result['records_extracted']
            counts.loaded = result['records_loaded']
            counts.rejected = sum(result['rejections'].values())
            counts.complete = result['complete']
    except SQLAlchemyError as exc:
        print(f'Błąd publikacji: {exc}', file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(json.dumps(result))
    return 0 if result['complete'] else 2


if __name__ == '__main__':
    sys.exit(main())
