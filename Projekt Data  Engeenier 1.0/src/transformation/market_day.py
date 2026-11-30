from datetime import datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo


RENEWABLE = {'solar', 'wind onshore', 'wind offshore', 'biomass', 'geothermal', 'other renewable',
             'hydro water reservoir', 'hydro run-of-river and poundage', 'hydro run-of-river'}
OTHER = {'battery', 'nuclear', 'waste', 'other', 'fossil brown coal/lignite', 'fossil hard coal', 'fossil gas',
         'fossil oil', 'fossil peat', 'fossil oil shale', 'fossil coal-derived gas', 'hydro pumped storage'}
AUXILIARY = {'battery consumption', 'load', 'residual load', 'cross border electricity trading', 'cross border physical flows',
             'renewable share of public power generation', 'renewable share of load', 'hydro pumped storage consumption'}


ALIASES = {'fossil brown coal / lignite': 'fossil brown coal/lignite', 'others': 'other',
           'other renewables': 'other renewable', 'renewable share of generation': 'renewable share of public power generation'}


def bounds(day):
    zone = ZoneInfo('Europe/Warsaw')
    return tuple(int(datetime.combine(d, time.min, zone).timestamp()) for d in (day, day + timedelta(days=1)))


def hourly(day, times, values, allow_negative=False):
    start, stop = bounds(day)
    if not isinstance(times, list) or not isinstance(values, list) or len(times) != len(values):
        raise ValueError('Niezgodne długości serii rynku.')
    if not times or any(type(t) is not int for t in times):
        raise ValueError('Brak prawidłowej osi czasu.')
    samples = [(t, v) for t, v in zip(times, values) if start <= t < stop]
    if len(samples) < 2:
        raise ValueError('Za mało pomiarów rynku.')
    step = samples[1][0] - samples[0][0]
    if step not in (900, 1800, 3600) or [t for t, _ in samples] != list(range(start, stop, step)):
        raise ValueError('Niepełna lub nieregularna doba rynku.')
    hours = {}
    for t, value in samples:
        if type(value) not in (int, float):
            raise ValueError('Brak wartości liczbowej rynku.')
        value = Decimal(str(value))
        if not value.is_finite() or (not allow_negative and value < 0):
            raise ValueError('Nieprawidłowa wartość rynku.')
        hour = t - t % 3600
        hours[hour] = hours.get(hour, Decimal(0)) + value * step / 3600
    return hours


def market_rows(day, power, price):
    if price.get('unit') != 'EUR / MWh' and price.get('unit') != 'EUR/MWh':
        raise ValueError('Nieobsługiwana jednostka ceny.')
    prices = hourly(day, price.get('unix_seconds'), price.get('price'), allow_negative=True)
    totals = dict.fromkeys(prices, Decimal(0))
    renewables = totals.copy()
    seen = set()
    for series in power['production_types']:
        name = series['name'].strip().lower()
        name = ALIASES.get(name, name)
        if name in AUXILIARY:
            continue
        if name not in RENEWABLE | OTHER or name in seen:
            raise ValueError(f'Nieznana lub powtórzona seria: {name}')
        seen.add(name)
        for hour, energy in hourly(day, power['unix_seconds'], series['data']).items():
            totals[hour] += energy
            if name in RENEWABLE:
                renewables[hour] += energy
    if not seen:
        raise ValueError('Brak serii produkcji.')
    return [{'hour': datetime.fromtimestamp(h, timezone.utc), 'generation': totals[h],
             'renewable': renewables[h], 'price': prices[h]} for h in prices]
