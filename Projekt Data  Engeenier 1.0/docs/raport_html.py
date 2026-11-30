"""Generuj samodzielny raport: python docs/raport_html.py docs/odbior-2025-01-15.csv"""
import argparse
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo


def number(value, scale=1):
    if not value:
        return '—'
    return f'{Decimal(value) * scale:,.2f}'.replace(',', '\u202f').replace('.', ',')


def generate(source):
    with source.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows or any(row['report_ok'] != 't' for row in rows):
        raise ValueError('Raport wymaga CSV z poprawnie odebranej doby.')
    zone = ZoneInfo('Europe/Warsaw')
    hours = [datetime.strptime(r['hour_start_utc'], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc) for r in rows]
    local = hours[0].astimezone(zone)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    start = midnight.astimezone(timezone.utc)
    end = (midnight + timedelta(days=1)).astimezone(timezone.utc)
    if hours != [start + timedelta(hours=i) for i in range((end - start) // timedelta(hours=1))]:
        raise ValueError('CSV nie zawiera kolejnych godzin pełnej polskiej doby.')
    title = f'Polski rynek energii · {local.date()}'
    peak = max(Decimal(row['consumption_mwh']) for row in rows)
    data = []
    for hour, row in zip(hours, rows):
        consumption = row['consumption_mwh']
        width = 100 * Decimal(consumption) / peak if peak else 0
        cells = [hour.astimezone(zone).strftime('%H:%M %z'), number(consumption), number(row['generation_mwh']),
                 number(row['renewable_share'], 100), number(row['price_eur_mwh']), number(row['difference_mwh']),
                 {'t': 'Tak', 'f': 'Nie', '': '—'}[row['demand_jump']]]
        data.append('<tr>' + ''.join(f'<td>{escape(v)}</td>' for v in cells) +
                    f'<td><span class="bar" style="width:{width:.2f}%"></span></td></tr>')
    labels = ['Godzina PL (UTC±)', 'Popyt [MWh]', 'Produkcja publiczna [MWh]', 'OZE [% produkcji]',
              'Cena [EUR/MWh]', 'Produkcja − popyt [MWh]', 'Zmiana popytu ≥20%', 'Profil popytu']
    headers = ''.join(f'<th scope="col">{escape(v)}</th>' for v in labels)
    document = f'''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>body{{font:1rem system-ui;color:#172734;margin:2rem}}section{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}td,th{{padding:.45rem;text-align:right;border-bottom:1px solid #ccc}}th{{background:#ebf3f5}}td:last-child{{min-width:6rem;text-align:left}}.bar{{display:inline-block;background:#087e83;height:.75rem}}</style>
<h1>{title}</h1><p>Zużycie: <b>{number(rows[0]['daily_mwh'])} MWh</b> · Szczyt kwadransowy: <b>{number(rows[0]['daily_peak_mw'])} MW</b> · Pokrycie: {len(rows)} godz.</p>
<section><table><caption>Godzinowe dane dla Polski. Słupki pokazują popyt względem największej wartości godzinowej tej doby.</caption><thead><tr>{headers}</tr></thead><tbody>{''.join(data)}</tbody></table></section>
<p>Źródła: PSE (zapotrzebowanie), Energy-Charts – Fraunhofer ISE (produkcja i cena). Różnica produkcji publicznej i popytu nie jest bilansem wymiany transgranicznej. Znak — oznacza brak wartości.</p></html>'''
    output = source.with_name(f'raport-{local.date()}.html')
    output.write_text(document, encoding='utf-8')
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    print(generate(parser.parse_args().csv))
