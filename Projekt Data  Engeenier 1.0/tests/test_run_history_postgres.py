import os
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text

from src.storage.run_history import track_run


def test_rollback_preserves_failed_attempt_and_successful_retry():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Wymagany TEST_DATABASE_URL')
    engine = create_engine(url)
    scope = {'name': f'test:{uuid4()}', 'day': date(2025, 1, 15)}
    insert = text('''INSERT INTO raw.energy_observations (source, business_date, payload, fetched_at)
                     VALUES (:name, :day, CAST('{}' AS jsonb), clock_timestamp())''')
    count = text('SELECT count(*) FROM raw.energy_observations WHERE source=:name')
    try:
        with pytest.raises(ValueError, match='rollback'):
            with track_run(engine, scope['name'], scope['day']) as run:
                run.extracted = 1
                with engine.begin() as conn:
                    conn.execute(insert, scope)
                    raise ValueError('rollback')
        with engine.connect() as conn:
            assert conn.execute(count, scope).scalar_one() == 0
        with track_run(engine, scope['name'], scope['day']) as run:
            run.extracted = 1
            with engine.begin() as conn:
                conn.execute(insert, scope)
            run.loaded = 1
        with engine.connect() as conn:
            assert conn.execute(count, scope).scalar_one() == 1
            attempts = conn.execute(text('''SELECT * FROM etl.pipeline_runs
                WHERE pipeline_name=:name AND business_date=:day'''), scope).mappings().all()
        assert len(attempts) == 2
        assert len({row['run_id'] for row in attempts}) == 2
        assert all(row['finished_at'] is not None and row['records_extracted'] == 1 for row in attempts)
        assert {(r['status'], r['records_loaded'], r['error_message']) for r in attempts} == {
            ('failed', 0, 'ValueError'), ('success', 1, None)}
    finally:
        with engine.begin() as conn:
            conn.execute(text('DELETE FROM raw.energy_observations WHERE source=:name'), scope)
            conn.execute(text('DELETE FROM etl.pipeline_runs WHERE pipeline_name=:name'), scope)
        engine.dispose()
