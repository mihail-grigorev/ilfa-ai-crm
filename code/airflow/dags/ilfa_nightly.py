from datetime import timedelta

import pendulum
from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG


with DAG(
    dag_id="ilfa_nightly_rfm_ltv",
    schedule="0 2 * * *",
    start_date=pendulum.datetime(2025, 1, 1, tz="Europe/Moscow"),
    catchup=False,
    max_active_runs=1,
) as dag:
    BashOperator(
        task_id="recalculate",
        bash_command="/home/airflow/crm-venv/bin/python -m app.services.spark_batch",
        retries=2,
        retry_delay=timedelta(minutes=5),
        execution_timeout=timedelta(hours=1),
        do_xcom_push=False,
    )
