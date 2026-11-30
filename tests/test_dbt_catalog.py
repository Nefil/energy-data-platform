import csv
from pathlib import Path

from src.transformation.market_day import ALIASES, AUXILIARY, OTHER, RENEWABLE


def test_seed_matches_market_validation():
    path = Path(__file__).resolve().parents[1] / 'dbt_project/seeds/technology_names.csv'
    with path.open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    names = {name: name for name in AUXILIARY | OTHER | RENEWABLE} | ALIASES
    assert len(rows) == len(names)
    assert {r['label']: (r['technology'], r['category']) for r in rows} == {
        k: (v, 'renewable' if v in RENEWABLE else 'other' if v in OTHER else 'auxiliary')
        for k, v in names.items()}