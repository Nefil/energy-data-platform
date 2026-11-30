from collections import Counter
from datetime import datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo


WARSAW = ZoneInfo('Europe/Warsaw')
QUARTER = timedelta(minutes=15)


def validate_day(day, records):
    """Records must be ordered from the oldest stored version to the newest."""
    start = datetime.combine(day, time.min, WARSAW).astimezone(timezone.utc)
    stop = datetime.combine(day + timedelta(days=1), time.min, WARSAW).astimezone(timezone.utc)
    expected = {start + i * QUARTER for i in range(1, (stop - start) // QUARTER + 1)}
    latest = {}
    rejected = Counter()
    superseded = 0
    for record in records:
        try:
            end = datetime.strptime(record['dtime_utc'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
        except (KeyError, ValueError, TypeError):
            rejected['invalid_timestamp'] += 1
            continue
        if end not in expected:
            rejected['outside_day_or_off_grid'] += 1
            continue
        superseded += end in latest
        latest[end] = record

    valid = {}
    for end, record in latest.items():
        if record.get('business_date') != day.isoformat():
            rejected['wrong_business_date'] += 1
            continue
        try:
            mw = Decimal(str(record.get('load_actual')))
        except InvalidOperation:
            mw = None
        if mw is None or not mw.is_finite() or mw < 0:
            rejected['invalid_load'] += 1
            continue
        valid[end] = mw

    return expected, valid, rejected, superseded


def summarize_day(day, records):
    expected, valid, rejected, superseded = validate_day(day, records)

    missing = sorted(expected.difference(valid))
    peak = max(valid.values()) if not missing else None
    return {'business_date': day.isoformat(), 'expected_intervals': len(expected),
            'valid_intervals': len(valid), 'superseded_versions': superseded,
            'rejections': dict(rejected), 'missing_ends_utc': [end.isoformat() for end in missing],
            'complete': not missing, 'peak_mw': str(peak) if peak is not None else None,
            'peak_starts_local': [(end - QUARTER).astimezone(WARSAW).isoformat()
                                  for end in sorted(valid) if valid[end] == peak]}
