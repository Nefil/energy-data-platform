from datetime import date
from unittest.mock import Mock

import pytest
from requests import HTTPError, Response, Session

from src.ingestion.api_client import ENDPOINT, fetch_day

DAY = date(2025, 1, 15)
NEXT = ENDPOINT + '?$after=abc'


def response(body, status=200):
    result = Response()
    result.status_code = status
    result._content = body.encode()
    return result


def test_follows_next_link_without_repeating_params():
    session = Mock(spec=Session)
    session.get.side_effect = [response('{"value":[{"id":1}],"nextLink":"?$after=abc"}'),
                               response('{"value":[{"id":2}]}')]
    assert fetch_day(session, DAY) == [{'id': 1}, {'id': 2}]
    first, second = session.get.call_args_list
    assert first.kwargs['params']['$filter'] == "business_date eq '2025-01-15'"
    assert second.args == (NEXT,)
    assert second.kwargs['params'] is None


@pytest.mark.parametrize('status', [401, 429, 503])
def test_failed_second_page_does_not_return_partial_result(status):
    session = Mock(spec=Session)
    session.get.side_effect = [response('{"value":[{}],"nextLink":"?$after=abc"}'), response('', status)]
    with pytest.raises(HTTPError):
        fetch_day(session, DAY)


@pytest.mark.parametrize('body', ['not JSON', '{}', '{"value":[null]}',
                                  '{"value":[],"nextLink":"https://example.org/other"}'])
def test_rejects_bad_page(body):
    session = Mock(spec=Session)
    session.get.return_value = response(body)
    with pytest.raises(ValueError):
        fetch_day(session, DAY)
    session.get.assert_called_once()


def test_detects_pagination_cycle():
    session = Mock(spec=Session)
    session.get.return_value = response('{"value":[],"nextLink":"?$after=abc"}')
    with pytest.raises(ValueError, match='Pętla'):
        fetch_day(session, DAY)
    assert session.get.call_count == 2


def test_empty_day():
    session = Mock(spec=Session)
    session.get.return_value = response('{"value":[]}')
    assert fetch_day(session, DAY) == []
