import argparse
import json
import sys
from datetime import date, datetime, timezone

import requests
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from src.ingestion.api_client import ENDPOINT, fetch_day, open_session
from src.storage.config import postgres_url
from src.storage.postgres_repository import save_day
from src.storage.run_history import track_run


def main():
    parser = argparse.ArgumentParser(description='Zapisz dobę danych PSE w PostgreSQL.')
    parser.add_argument('day', type=date.fromisoformat)
    day = parser.parse_args().day
    engine = create_engine(postgres_url(), hide_parameters=True, connect_args={'connect_timeout': 5})
    try:
        with track_run(engine, 'load_raw', day) as counts:
            with open_session() as session:
                records = fetch_day(session, day)
            counts.extracted = len(records)
            loaded = save_day(engine, ENDPOINT, day, records, datetime.now(timezone.utc))
            counts.loaded = loaded
    except (requests.RequestException, ValueError, SQLAlchemyError) as exc:
        print(f'Nie udało się załadować danych: {exc}', file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(json.dumps({'business_date': day.isoformat(), 'records_extracted': len(records),
                      'records_loaded': loaded}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
