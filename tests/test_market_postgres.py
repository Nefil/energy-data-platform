import os
from datetime import date

import pytest
from sqlalchemy import create_engine, text

from src.pipeline.market import publish_market, store_snapshot
from src.transformation.market_day import bounds


def test_replay_and_correct_market_in_isolated_test_db():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Wymagany TEST_DATABASE_URL')
    day = date(2098, 1, 15)
    engine = create_engine(url)
    start, stop = bounds(day)
    ticks = list(range(start, stop, 3600))
    prices = {'unit': 'EUR/MWh', 'unix_seconds': ticks, 'price': [20] * 24}
    power = {'unix_seconds': ticks, 'production_types': [{'name': 'Solar', 'data': [80] * 24}]}
    try:
        with engine.connect() as conn:
            if conn.execute(text('SELECT count(*) FROM raw.market_snapshots WHERE business_date=:day'), {'day': day}).scalar_one():
                pytest.skip('Data testowa jest już zajęta')
        try:
            store_snapshot(engine, day, power, prices)
            assert publish_market(engine, day) == 24
            store_snapshot(engine, day, power, prices)
            assert publish_market(engine, day) == 0
            prices['price'][0] = -12
            store_snapshot(engine, day, power, prices)
            publish_market(engine, day)
            with engine.connect() as conn:
                rows = conn.execute(text('''SELECT count(*),sum(generation_mwh),min(price_eur_mwh)
                    FROM analytics.pl_market_hour WHERE business_date=:day'''), {'day': day}).one()
                assert tuple(rows) == (24, 1920, -12)
        finally:
            with engine.begin() as conn:
                conn.execute(text('DELETE FROM analytics.pl_market_hour WHERE business_date=:day'), {'day': day})
                conn.execute(text('DELETE FROM raw.market_snapshots WHERE business_date=:day'), {'day': day})
    finally:
        engine.dispose()
