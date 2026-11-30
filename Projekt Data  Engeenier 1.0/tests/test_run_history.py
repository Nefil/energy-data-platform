from datetime import date
from unittest.mock import MagicMock

import pytest
from requests import HTTPError, Response
from sqlalchemy.exc import SQLAlchemyError

from src.storage.run_history import track_run

DAY = date(2025, 1, 15)


@pytest.mark.parametrize(('complete', 'status'), [(True, 'success'), (False, 'incomplete')])
def test_records_counts_after_work(complete, status):
    engine = MagicMock()
    execute = engine.begin.return_value.__enter__.return_value.execute
    with track_run(engine, 'load_analytics', DAY) as run:
        assert execute.call_count == 1
        run.extracted, run.loaded, run.rejected, run.complete = 96, 7, 1, complete
    start, finish = [call.args[1] for call in execute.call_args_list]
    assert start['name'] == 'load_analytics' and start['day'] == DAY
    assert finish == {'id': start['id'], 'status': status, 'message': None,
                      'extracted': 96, 'loaded': 7, 'rejected': 1}


def test_http_failure_records_code_not_url_and_retry_gets_new_id():
    engine = MagicMock()
    execute = engine.begin.return_value.__enter__.return_value.execute
    response = Response()
    response.status_code = 401
    with pytest.raises(HTTPError):
        with track_run(engine, 'load_raw', DAY):
            raise HTTPError('sensitive URL', response=response)
    with track_run(engine, 'load_raw', DAY):
        pass
    first, failure, second, success = [call.args[1] for call in execute.call_args_list]
    assert failure['message'] == 'HTTPError (HTTP 401)'
    assert failure['status'] == 'failed' and success['status'] == 'success'
    assert first['id'] != second['id']


def test_failure_of_audit_does_not_replace_original_error():
    engine = MagicMock()
    engine.begin.return_value.__enter__.return_value.execute.side_effect = [None, SQLAlchemyError()]
    with pytest.raises(ValueError, match='pierwotny'):
        with track_run(engine, 'load_raw', DAY):
            raise ValueError('pierwotny')
