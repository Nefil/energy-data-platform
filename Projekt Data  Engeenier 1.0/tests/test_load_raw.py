import json
from datetime import date, timezone
from unittest.mock import MagicMock, Mock

import pytest
from requests import Timeout
from sqlalchemy.exc import SQLAlchemyError

from src.pipeline import load_raw


@pytest.fixture
def cli(monkeypatch):
    engine = MagicMock()
    session_context = MagicMock()
    fetch = Mock()
    save = Mock()
    monkeypatch.setattr(load_raw.sys, 'argv', ['load_raw', '2025-01-15'])
    monkeypatch.setenv('PGPORT', '55432')
    monkeypatch.setattr(load_raw, 'create_engine', Mock(return_value=engine))
    monkeypatch.setattr(load_raw, 'open_session', Mock(return_value=session_context))
    monkeypatch.setattr(load_raw, 'fetch_day', fetch)
    monkeypatch.setattr(load_raw, 'save_day', save)
    return engine, session_context, fetch, save


@pytest.mark.parametrize(('records', 'inserted'), [([], 0), ([{'load_actual': 120}], 1),
                                                   ([{'load_actual': 120}], 0)])
def test_reports_extracted_and_inserted_separately(cli, capsys, records, inserted):
    engine, session_context, fetch, save = cli
    fetch.return_value = records
    save.return_value = inserted

    assert load_raw.main() == 0

    output = capsys.readouterr()
    assert output.err == ''
    assert json.loads(output.out) == {'business_date': '2025-01-15',
                                      'records_extracted': len(records), 'records_loaded': inserted}
    day = date(2025, 1, 15)
    fetch.assert_called_once_with(session_context.__enter__.return_value, day)
    save.assert_called_once()
    db, source, requested_day, payload, fetched_at = save.call_args.args
    assert (db, source, requested_day, payload) == (engine, load_raw.ENDPOINT, day, records)
    assert fetched_at.tzinfo == timezone.utc
    engine.dispose.assert_called_once_with()


@pytest.mark.parametrize('error', [Timeout('timeout'), ValueError('błędna strona')])
def test_extraction_error_never_calls_storage(cli, capsys, error):
    engine, session_context, fetch, save = cli
    fetch.side_effect = error

    assert load_raw.main() == 1

    output = capsys.readouterr()
    assert not output.out
    assert str(error) in output.err
    save.assert_not_called()
    session_context.__exit__.assert_called_once()
    engine.dispose.assert_called_once_with()


def test_database_error_does_not_report_success(cli, capsys):
    engine, _, fetch, save = cli
    fetch.return_value = [{'load_actual': 120}]
    save.side_effect = SQLAlchemyError('błąd zapisu')

    assert load_raw.main() == 1

    output = capsys.readouterr()
    assert not output.out
    assert 'błąd zapisu' in output.err
    engine.dispose.assert_called_once_with()
