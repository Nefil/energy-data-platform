import os
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from src.pipeline.load_analytics import publish_day
from src.storage.postgres_repository import save_day


def test_publish_short_day_and_apply_corrections():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Wymagany TEST_DATABASE_URL')
    engine = create_engine(url)
    source = f'test:{uuid4()}'
    day = date(2025, 3, 30)
    start = datetime(2025, 3, 29, 23)
    fetched = datetime.now(timezone.utc)
    rows = [{'dtime_utc': str(start + timedelta(minutes=15 * n)), 'business_date': day.isoformat(),
             'load_actual': 100} for n in range(1, 93)]

    def daily():
        with engine.connect() as conn:
            return tuple(conn.execute(text('''SELECT valid_intervals, expected_intervals, consumption_mwh, peak_mw
                FROM analytics.fact_energy_daily WHERE source=:src'''), {'src': source}).one())

    try:
        save_day(engine, source, day, rows, fetched)
        assert publish_day(engine, day, source)['complete']
        assert publish_day(engine, day, source)['records_removed'] == 0
        assert daily() == (92, 92, 2300, 100)
        with engine.connect() as conn:
            assert conn.execute(text('SELECT count(*) FROM analytics.fact_energy_hourly WHERE source=:src AND consumption_mwh=100'), {'src': source}).scalar_one() == 23
        save_day(engine, source, day, [{**rows[0], 'load_actual': 120}], fetched + timedelta(seconds=1))
        publish_day(engine, day, source)
        assert daily() == (92, 92, 2305, 120)
        save_day(engine, source, day, [{**rows[0], 'load_actual': None}], fetched + timedelta(seconds=2))
        assert publish_day(engine, day, source)['records_removed'] == 1
        assert daily() == (91, 92, None, None)
        assert save_day(engine, source, day, [rows[0]], fetched + timedelta(seconds=3)) == 0
        restored = publish_day(engine, day, source)
        assert restored['complete'] and restored['records_loaded'] == 1
        assert daily() == (92, 92, 2300, 100)
        assert publish_day(engine, day, source)['records_loaded'] == 0
    finally:
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM analytics.fact_load_quarter WHERE source=:src'), {'src': source})
            conn.execute(text('DELETE FROM raw.energy_observations WHERE source=:src'), {'src': source})
        engine.dispose()
