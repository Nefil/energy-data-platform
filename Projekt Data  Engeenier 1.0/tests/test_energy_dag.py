import runpy
from pathlib import Path

import pytest

pytest.importorskip('airflow', reason='Test wymaga środowiska Apache Airflow 2.11')
import pendulum
from airflow.timetables.base import TimeRestriction


@pytest.fixture(scope='module')
def dag():
    path = Path(__file__).resolve().parents[1] / 'dags' / 'energy_pipeline.py'
    return runpy.run_path(str(path))['dag']


def test_schedule_and_dependencies(dag):
    assert dag.schedule_interval == '0 6 * * *'
    assert dag.timezone.name == 'UTC'
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    assert set(dag.task_ids) == {'load_raw', 'publish_and_check', 'publish_market', 'build_warehouse'}
    assert dag.get_task('load_raw').downstream_task_ids == {'publish_and_check'}
    market = dag.get_task('publish_market')
    assert not market.upstream_task_ids and market.downstream_task_ids == {'build_warehouse'}
    assert dag.get_task('build_warehouse').upstream_task_ids == {'publish_and_check', 'publish_market'}
    assert '-m src.pipeline.market ' in market.bash_command
    assert dag.get_task('publish_and_check').retries == 2


@pytest.mark.parametrize(('interval_end', 'expected'), [
    ('2025-03-31T06:00:00Z', '2025-03-30'),
    ('2025-10-27T06:00:00Z', '2025-10-26'),
    ('2026-01-01T06:00:00Z', '2025-12-31'),
])
def test_scheduled_tasks_render_same_previous_local_day(dag, interval_end, expected):
    end = pendulum.parse(interval_end)
    restriction = TimeRestriction(earliest=end.subtract(days=1), latest=None, catchup=True)
    info = dag.timetable.next_dagrun_info(last_automated_data_interval=None, restriction=restriction)
    assert info is not None
    assert info.run_after == end and info.data_interval.end == end
    context = {'data_interval_end': info.data_interval.end}
    for task in dag.tasks:
        rendered = task.render_template(task.env['BUSINESS_DATE'], context)
        assert rendered == expected
