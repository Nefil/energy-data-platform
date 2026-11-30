import os
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from src.storage.postgres_repository import save_day

DAY = date(2025, 1, 15)


@pytest.fixture
def store():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Wymagany TEST_DATABASE_URL')
    engine = create_engine(url)
    source = f'test:{uuid4()}'
    try:
        yield engine, source
    finally:
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM raw.energy_observations WHERE source=:src'), {'src': source})
        engine.dispose()


def payloads(engine, source):
    with engine.connect() as conn:
        return conn.execute(text('SELECT payload FROM raw.energy_observations WHERE source=:src ORDER BY id'),
                            {'src': source}).scalars().all()


def test_reload_and_correction(store):
    engine, source = store
    now = datetime.now(timezone.utc)
    original = {'dtime_utc': '2025-01-15 09:00:00', 'load_actual': 120}
    corrected = {**original, 'load_actual': 123}
    assert save_day(engine, source, DAY, [original], now) == 1
    assert save_day(engine, source, DAY, [original], now) == 0
    assert save_day(engine, source, DAY, [corrected], now) == 1
    assert payloads(engine, source) == [original, corrected]


def test_invalid_batch_rolls_back(store):
    engine, source = store
    with pytest.raises(IntegrityError):
        save_day(engine, source, DAY, [{'load_actual': 100}, 'nie jest obiektem'], datetime.now(timezone.utc))
    assert payloads(engine, source) == []
