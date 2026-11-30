import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text


DAY = date(2025, 10, 26)
START = datetime(2025, 10, 25, 22, tzinfo=timezone.utc)
SOURCE = 'https://api.raporty.pse.pl/api/kse-load'
REPORT = Path(__file__).resolve().parents[1] / 'sql' / 'acceptance_report.sql'


def test_full_autumn_day_and_missing_market_hour():
    url = os.getenv('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Wymagany TEST_DATABASE_URL z dedykowaną bazą testową')
    engine = create_engine(url)
    # W CI psql podstawia :'day'; tutaj tę samą wartość wiąże sterownik psycopg.
    query = REPORT.read_text(encoding='utf-8-sig').replace(":'day'", '%(day)s')
    try:
        with engine.connect() as conn:
            tx = conn.begin()
            try:
                snapshot = conn.execute(text('''INSERT INTO raw.market_snapshots
                    (business_date, power, price, fingerprint) VALUES (:day, '{}', '{}', 'report-test')
                    RETURNING id'''), {'day': DAY}).scalar_one()
                conn.execute(text('''INSERT INTO analytics.fact_load_quarter
                    (source,business_date,end_utc,load_mw) VALUES (:source,:day,:end,:mw)'''),
                    [{'source': SOURCE, 'day': DAY, 'end': START + timedelta(minutes=15 * (i + 1)),
                      'mw': 120 if 4 <= i < 8 else 100} for i in range(100)])
                conn.execute(text('''INSERT INTO analytics.pl_market_hour
                    (hour_start_utc,business_date,snapshot_id,generation_mwh,renewable_mwh,price_eur_mwh)
                    VALUES (:hour,:day,:snapshot,80,20,-5)'''),
                    [{'hour': START + timedelta(hours=i), 'day': DAY, 'snapshot': snapshot}
                     for i in range(25)])

                rows = conn.exec_driver_sql(query, {'day': DAY}).mappings().all()
                assert [r['hour_start_utc'] for r in rows] == [
                    (START + timedelta(hours=i)).replace(tzinfo=None) for i in range(25)]
                assert all(r['report_ok'] and r['daily_mwh'] == 2520 and r['daily_peak_mw'] == 120
                           for r in rows)
                assert rows[1]['demand_jump'] is True  # 100 → 120: dokładnie próg 20%.
                assert rows[2]['demand_jump'] is False
                assert rows[1]['difference_mwh'] == -40
                assert rows[1]['renewable_share'] == Decimal('0.25')
                assert rows[1]['price_eur_mwh'] == -5

                gap = START + timedelta(hours=4)
                conn.execute(text('DELETE FROM analytics.pl_market_hour WHERE hour_start_utc=:hour'),
                             {'hour': gap})
                rows = conn.exec_driver_sql(query, {'day': DAY}).mappings().all()
                assert len(rows) == 25
                assert [r['hour_start_utc'] for r in rows if not r['report_ok']] == [gap.replace(tzinfo=None)]
                assert rows[4]['consumption_mwh'] == 100 and rows[4]['generation_mwh'] is None
            finally:
                tx.rollback()
    finally:
        engine.dispose()
