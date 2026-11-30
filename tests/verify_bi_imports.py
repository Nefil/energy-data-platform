"""Check the native SQL of the three PBIP imports in the single-day acceptance stack."""
import csv
import io
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def imported(table):
    partition, = table['partitions']
    expression = partition['source']['expression']
    match = re.fullmatch(r'PostgreSQL\.Database\(Serwer, Baza, \[Query="((?:[^"]|"")*)"\]\)', expression)
    if not match:
        raise ValueError(f"Nieobsługiwana postać zapytania Power Query: {table['name']}")
    sql = match[1].replace('""', '"')
    cmd = ['docker', 'compose', 'exec', '-T', 'postgres', 'psql', '-X', '-U', 'energy', '-d', 'energy',
           '--csv', '-q', '-v', 'ON_ERROR_STOP=1', '-f', '-']
    result = subprocess.run(cmd, input=f'BEGIN READ ONLY;\n{sql};\nROLLBACK;\n',
                            stdout=subprocess.PIPE, text=True, check=True, cwd=ROOT, timeout=30)
    reader = csv.DictReader(io.StringIO(result.stdout))
    assert reader.fieldnames == [c['sourceColumn'] for c in table['columns']], table['name']
    return list(reader)


def verify():
    tables = json.loads((ROOT / 'powerbi/Energy.SemanticModel/model.bim').read_text(encoding='utf-8-sig'))['model']['tables']
    data = {t['name']: imported(t) for t in tables}
    with (ROOT / 'acceptance-report.csv').open(encoding='utf-8-sig', newline='') as stream:
        expected = list(csv.DictReader(stream))
    for table, key in [('Godziny', 'hour_start_utc'), ('Rynek PL', 'hour_utc')]:
        rows = sorted(data[table], key=lambda r: r[key])
        assert len(rows) == len(expected) == 24, table
        for row, ref in zip(rows, expected):
            assert row[key] == ref['hour_start_utc'], (table, row[key])
            for col in row.keys() - {key}:
                if col == 'demand_jump' or not ref[col]:
                    assert row[col] == ref[col], (row[key], col)
                else:
                    assert round(Decimal(row[col]), 8) == round(Decimal(ref[col]), 8), (row[key], col)
    day, = data['Doby']
    assert day['business_date'] == '2025-01-15'
    assert day['valid_intervals'] == day['expected_intervals'] == '96'
    assert Decimal(day['consumption_mwh']) == Decimal(expected[0]['daily_mwh'])
    print('PBIP: 3 zapytania SQL zgodne z modelem i odbiorem (24 godziny, 96 kwadransów).')


if __name__ == '__main__':
    verify()
