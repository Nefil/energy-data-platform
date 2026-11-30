import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1] / 'powerbi'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def test_powerbi_files_are_json():
    for path in ROOT.rglob('*'):
        if '.pbi' not in path.parts and path.suffix in {'.json', '.bim', '.pbip', '.pbir', '.pbism'}:
            assert isinstance(read(path), dict), path


def test_visual_fields_resolve_in_model():
    report = ROOT / read(ROOT / 'Energy.pbip')['artifacts'][0]['report']['path']
    model = report / read(report / 'definition.pbir')['datasetReference']['byPath']['path']
    assert (model / 'definition.pbism').is_file()
    tables = {t['name']: t for t in read(model / 'model.bim')['model']['tables']}
    pages = report / 'definition' / 'pages'
    visuals = set()
    for name in read(pages / 'pages.json')['pageOrder']:
        assert read(pages / name / 'page.json')['name'] == name
        for path in (pages / name / 'visuals').glob('*/visual.json'):
            visual = read(path)['visual']
            visuals.add(visual['visualType'])
            for role in visual['query']['queryState'].values():
                for projection in role['projections']:
                    kind, field = next(iter(projection['field'].items()))
                    table = tables[field['Expression']['SourceRef']['Entity']]
                    members = table[{'Column': 'columns', 'Measure': 'measures'}[kind]]
                    assert field['Property'] in {member['name'] for member in members}, path
    assert {'lineChart', 'tableEx'} <= visuals
