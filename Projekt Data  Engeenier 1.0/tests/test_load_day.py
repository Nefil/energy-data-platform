from datetime import date, datetime, timedelta

import pytest

from src.transformation.load_day import summarize_day


def series(day, first_end, count):
    start = datetime.fromisoformat(first_end)
    return [{'business_date': day.isoformat(), 'load_actual': 100,
             'dtime_utc': str(start + timedelta(minutes=15 * i))} for i in range(count)]


@pytest.mark.parametrize(('day', 'first_end', 'count'), [
    (date(2025, 1, 15), '2025-01-14 23:15:00', 96),
    (date(2025, 3, 30), '2025-03-29 23:15:00', 92),
    (date(2025, 10, 26), '2025-10-25 22:15:00', 100),
])
def test_calendar_and_last_quarter(day, first_end, count):
    rows = series(day, first_end, count)
    rows[-1]['load_actual'] = '125.25'
    report = summarize_day(day, rows)
    assert report['complete']
    assert report['expected_intervals'] == report['valid_intervals'] == count
    assert report['peak_mw'] == '125.25'
    assert report['peak_starts_local'][0].startswith(f'{day}T23:45:00')


def test_peaks_in_repeated_hour_have_distinct_offsets():
    day = date(2025, 10, 26)
    rows = series(day, '2025-10-25 22:15:00', 100)
    rows[8]['load_actual'] = rows[12]['load_actual'] = 130
    report = summarize_day(day, rows)
    assert report['peak_starts_local'] == ['2025-10-26T02:00:00+02:00', '2025-10-26T02:00:00+01:00']


@pytest.mark.parametrize('bad_mw', [None, True, 'NaN', 'Infinity', -1, 'abc'])
def test_invalid_correction_does_not_restore_old_value(bad_mw):
    day = date(2025, 1, 15)
    rows = series(day, '2025-01-14 23:15:00', 96)
    report = summarize_day(day, [*rows, {**rows[0], 'load_actual': bad_mw}])
    assert report['superseded_versions'] == 1
    assert report['rejections'] == {'invalid_load': 1}
    assert report['missing_ends_utc'] == ['2025-01-14T23:15:00+00:00']
    assert report['peak_mw'] is None and not report['complete']


def test_empty_day_is_not_zero_demand():
    report = summarize_day(date(2025, 1, 15), [])
    assert report['valid_intervals'] == 0
    assert len(report['missing_ends_utc']) == 96
    assert report['peak_mw'] is None


def test_wrong_date_bad_timestamp_and_off_grid_are_counted():
    day = date(2025, 1, 15)
    row = series(day, '2025-01-14 23:15:00', 1)[0]
    report = summarize_day(day, [{**row, 'business_date': '2025-01-16'}, {},
                                 {**row, 'dtime_utc': '2025-01-15 10:13:00'}])
    assert report['rejections'] == {'wrong_business_date': 1, 'invalid_timestamp': 1,
                                    'outside_day_or_off_grid': 1}
    assert report['valid_intervals'] == 0
