import argparse
import json
import sys
from datetime import date, datetime, timezone

import requests
from src.ingestion.api_client import ENDPOINT, fetch_day, open_session


def main():
    parser = argparse.ArgumentParser(description='Pobierz dobę pomiarów PSE.')
    parser.add_argument('day', type=date.fromisoformat, metavar='RRRR-MM-DD')
    day = parser.parse_args().day
    try:
        with open_session() as session:
            records = fetch_day(session, day)
    except (requests.RequestException, ValueError) as exc:
        print(f'Nie udało się pobrać danych PSE: {exc}', file=sys.stderr)
        return 1
    print(json.dumps({'source': ENDPOINT, 'business_date': day.isoformat(), 'fetched_at': datetime.now(timezone.utc).isoformat(), 'records_extracted': len(records), 'value': records}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
