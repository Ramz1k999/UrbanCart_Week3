"""
UrbanCart daily sales pipeline (Week 3).

Every day at 06:00 Tashkent time, load yesterday's POS files into the warehouse, check the data
quality, publish the mart and write the daily report.

[wait_for_sales, create_tables] >> load_sales >> check_quality >> build_daily_summary >> write_report
"""
from __future__ import annotations

from contextlib import closing
from datetime import timedelta

import pendulum
from airflow.exceptions import AirflowFailException
from airflow.providers.standard.sensors.python import PythonSensor
from airflow.sdk import DAG, Variable, task

TIMEZONE = "Asia/Tashkent"


def get_business_date(logical_date):
    """The 06:00 run of 6 December processes business day 5 December."""
    return logical_date.astimezone(pendulum.timezone(TIMEZONE)).date() - timedelta(days=1)


def get_landing_dir():
    return Variable.get("urbancart_landing_dir", default="/opt/airflow/data/landing")


def get_connection():
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    return PostgresHook(postgres_conn_id="urbancart_dw").get_conn()


def sales_have_arrived(logical_date, **context):
    from urbancart import files

    min_share = float(Variable.get("urbancart_min_store_share", default="0.8"))
    return files.sales_ready(get_landing_dir(), get_business_date(logical_date), min_share)


with DAG(
    dag_id="urbancart_daily",
    schedule="0 6 * * *",
    start_date=pendulum.datetime(2026, 12, 2, tz=TIMEZONE),
    end_date=pendulum.datetime(2026, 12, 15, 6, tz=TIMEZONE),
    catchup=True,
    max_active_runs=1,
    default_args={
        "owner": "data-team",
        "retries": 2,
        "retry_delay": timedelta(minutes=5),
    },
    tags=["urbancart"],
) as dag:

    wait_for_sales = PythonSensor(
        task_id="wait_for_sales",
        python_callable=sales_have_arrived,
        mode="reschedule",
        poke_interval=timedelta(minutes=10).total_seconds(),
        timeout=timedelta(hours=3).total_seconds(),
    )

    @task
    def create_tables():
        from urbancart import warehouse

        with closing(get_connection()) as conn:
            warehouse.create_tables(conn)

    @task
    def load_sales(logical_date=None):
        from urbancart import files, transform, warehouse

        day = get_business_date(logical_date)
        landing_dir = get_landing_dir()
        expected = files.expected_stores(landing_dir, day)
        catalog = transform.load_catalog(landing_dir)
        batches = {}
        for store, path in files.list_sales_files(landing_dir, day).items():
            if store in expected:
                batches[store] = transform.read_sales_file(path, day, catalog)
        with closing(get_connection()) as conn:
            warehouse.load_sales(conn, day, batches)
        return {
            "business_date": day.isoformat(),
            "stores": len(batches),
            "rows_loaded": sum(len(batch.rows) for batch in batches.values()),
        }

    @task
    def check_quality(logical_date=None):
        from urbancart import warehouse

        day = get_business_date(logical_date)
        max_reject_rate = float(Variable.get("urbancart_max_reject_rate", default="0.05"))
        with closing(get_connection()) as conn:
            problems = warehouse.check_quality(conn, day, max_reject_rate)
        if problems:
            raise AirflowFailException(f"Quality check failed for {day}: {', '.join(problems)}")

    @task
    def build_daily_summary(logical_date=None):
        from urbancart import warehouse

        with closing(get_connection()) as conn:
            warehouse.build_daily_summary(conn, get_business_date(logical_date))

    @task
    def write_report(logical_date=None):
        import json
        from pathlib import Path

        from urbancart import files, report

        day = get_business_date(logical_date)
        landing_dir = get_landing_dir()
        expected = files.expected_stores(landing_dir, day)
        found = files.list_sales_files(landing_dir, day)
        with closing(get_connection()) as conn:
            result = report.build_report(conn, day, expected, found)
        reports_dir = Path(Variable.get("urbancart_reports_dir", default="/opt/airflow/reports"))
        reports_dir.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, indent=2, ensure_ascii=False)
        (reports_dir / f"{day.isoformat()}.json").write_text(text, encoding="utf-8")

    (
        [wait_for_sales, create_tables()]
        >> load_sales()
        >> check_quality()
        >> build_daily_summary()
        >> write_report()
    )
