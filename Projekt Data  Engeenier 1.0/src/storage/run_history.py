import logging
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


@dataclass
class RunCounts:
    extracted: int = 0
    loaded: int = 0
    rejected: int = 0
    complete: bool = True


def _finish(engine, run_id, counts, status, message=None):
    with engine.begin() as conn:
        conn.execute(text('''UPDATE etl.pipeline_runs SET finished_at=clock_timestamp(),
            status=:status, records_extracted=:extracted, records_loaded=:loaded,
            records_rejected=:rejected, error_message=:message WHERE run_id=:id'''),
            {'id': run_id, 'status': status, 'message': message, 'extracted': counts.extracted,
             'loaded': counts.loaded, 'rejected': counts.rejected})


@contextmanager
def track_run(engine, name, day):
    run_id = uuid4()
    counts = RunCounts()
    with engine.begin() as conn:
        conn.execute(text('''INSERT INTO etl.pipeline_runs (run_id, pipeline_name, business_date)
            VALUES (:id, :name, :day)'''), {'id': run_id, 'name': name, 'day': day})
    try:
        yield counts
    except Exception as exc:
        code = getattr(getattr(exc, 'response', None), 'status_code', None)
        message = type(exc).__name__
        if isinstance(code, int):
            message += f' (HTTP {code})'
        try:
            _finish(engine, run_id, counts, 'failed', message)
        except SQLAlchemyError:
            logging.getLogger(__name__).error('Nie zapisano statusu próby %s.', run_id)
        raise
    else:
        _finish(engine, run_id, counts, 'success' if counts.complete else 'incomplete')
