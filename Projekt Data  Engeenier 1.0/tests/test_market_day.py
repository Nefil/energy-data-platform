from datetime import date
from decimal import Decimal

import pytest

from src.transformation.market_day import bounds, market_rows


@pytest.mark.parametrize(('day', 'hours'), [(date(2025, 1, 15), 24), (date(2025, 3, 30), 23),
                                          (date(2025, 10, 26), 25)])
def test_power_and_price_use_independent_grids(day, hours):
    start, end = bounds(day)
    ticks = list(range(start, end, 900))
    power = {'unix_seconds': ticks, 'production_types': [
        {'name': 'Solar', 'data': [0, 40, 0, 40] * hours},
        {'name': 'Fossil hard coal', 'data': [80] * len(ticks)},
        {'name': 'Load', 'data': [999] * len(ticks)}]}
    prices = {'unit': 'EUR / MWh', 'unix_seconds': list(range(start, end, 3600)), 'price': [-3] * hours}
    rows = market_rows(day, power, prices)
    assert len({r['hour'] for r in rows}) == hours
    assert all((r['renewable'], r['generation'], r['price']) == (20, 100, -3) for r in rows)
    power['production_types'][0]['data'][1] = None
    with pytest.raises(ValueError):
        market_rows(day, power, prices)


def test_price_unit_grid_and_unknown_series_are_not_silently_accepted():
    day = date(2025, 1, 15)
    start, end = bounds(day)
    ticks = list(range(start, end, 3600))
    power = {'unix_seconds': ticks, 'production_types': [{'name': 'Unknown', 'data': [50] * 24}]}
    prices = {'unit': 'PLN/MWh', 'unix_seconds': ticks, 'price': [20] * 24}
    with pytest.raises(ValueError, match='jednostka'):
        market_rows(day, power, prices)
    prices['unit'] = 'EUR/MWh'
    with pytest.raises(ValueError, match='seria'):
        market_rows(day, power, prices)
    prices['unix_seconds'] = ticks[:-1]
    prices['price'] = prices['price'][:-1]
    with pytest.raises(ValueError, match='doba'):
        market_rows(day, power, prices)
