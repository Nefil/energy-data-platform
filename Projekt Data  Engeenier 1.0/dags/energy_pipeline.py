from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.operators.bash import BashOperator


BUSINESS_DATE = "{{ data_interval_end.in_timezone('Europe/Warsaw').subtract(days=1).to_date_string() }}"

with DAG(
    dag_id='daily_pse_load',
    start_date=pendulum.datetime(2025, 1, 1, 6, tz='UTC'),
    schedule='0 6 * * *',
    catchup=False,
    max_active_runs=1,
    default_args={'retries': 2, 'retry_delay': timedelta(minutes=10),
                  'execution_timeout': timedelta(minutes=30)},
) as dag:
    def command(task_id, module):
        return BashOperator(task_id=task_id,
                            bash_command=f'exec /opt/energy/venv/bin/python -m {module} "$BUSINESS_DATE"',
                            cwd='/opt/energy', env={'BUSINESS_DATE': BUSINESS_DATE},
                            append_env=True, do_xcom_push=False, skip_on_exit_code=None)

    raw = command('load_raw', 'src.pipeline.load_raw')
    analytics = command('publish_and_check', 'src.pipeline.load_analytics')
    raw >> analytics
    market = command('publish_market', 'src.pipeline.market')
    warehouse = BashOperator(task_id='build_warehouse', cwd='/opt/energy/dbt_project',
                             bash_command='exec /opt/energy/dbt-env/bin/dbt build --profiles-dir .',
                             env={'BUSINESS_DATE': BUSINESS_DATE}, append_env=True, do_xcom_push=False)
    [analytics, market] >> warehouse
