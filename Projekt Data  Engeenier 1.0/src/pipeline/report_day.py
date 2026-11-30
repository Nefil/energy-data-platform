import argparse
import json
import sys
from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from src.ingestion.api_client import ENDPOINT
from src.storage.config import postgres_url
from src.storage.postgres_repository import read_day
from src.transformation.load_day import summarize_day


def main():
    parser = argparse.ArgumentParser(description='Wyznacz szczyt zapotrzebowania z zapisanej doby PSE.')
    parser.add_argument('day', type=date.fromisoformat)
    day = parser.parse_args().day
    engine = create_engine(postgres_url(), hide_parameters=True, connect_args={'connect_timeout': 5})
    try:
        with engine.connect() as conn:
            records = read_day(conn, ENDPOINT, day)
            report = summarize_day(day, records)
    except SQLAlchemyError as exc:
        print(f'Nie udało się odczytać danych: {exc}', file=sys.stderr)
        return 1
    finally:
        engine.dispose()
    print(json.dumps(report))
    return 0 if report['complete'] else 2


if __name__ == '__main__':
    sys.exit(main())
