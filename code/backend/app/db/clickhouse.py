from datetime import date

import clickhouse_connect

from app.config import settings


def get_ch_client():
    return clickhouse_connect.get_client(
        host=settings.CLICKHOUSE_HOST,
        port=settings.CLICKHOUSE_PORT,
        username=settings.CLICKHOUSE_USER,
        password=settings.CLICKHOUSE_PASSWORD,
        database=settings.CLICKHOUSE_DB,
    )


def get_visit_services(
    client, patient_id: str, visit_date: date | None, visit_id: int | None = None
) -> list[tuple[str, str]]:
    if visit_date is None:
        return []
    return client.query(
        f"""
        SELECT DISTINCT service_name, service_category
        FROM {settings.CLICKHOUSE_DB}.fact_visit_items
        WHERE patient_id = %(pid)s AND visit_date = %(visit_date)s
          AND visit_id = (
              SELECT max(visit_id) FROM {settings.CLICKHOUSE_DB}.fact_visit_items
              WHERE patient_id = %(pid)s AND visit_date = %(visit_date)s
                AND (%(vid)s = 0 OR visit_id = %(vid)s)
          )
        """,
        parameters={"pid": patient_id, "visit_date": visit_date, "vid": visit_id or 0},
    ).result_rows


def ensure_clickhouse_schema():
    root_client = clickhouse_connect.get_client(
        host=settings.CLICKHOUSE_HOST,
        port=settings.CLICKHOUSE_PORT,
        username=settings.CLICKHOUSE_USER,
        password=settings.CLICKHOUSE_PASSWORD,
    )
    root_client.command(f"CREATE DATABASE IF NOT EXISTS {settings.CLICKHOUSE_DB}")
    client = get_ch_client()

    statements = [
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.rt_visits (
            visit_id UInt64,
            patient_id String,
            visit_date Date,
            author Nullable(String),
            raw_comment Nullable(String),
            is_empty_visit UInt8,
            total_sum Decimal(12, 2),
            source_layer String DEFAULT 'speed',
            updated_at DateTime DEFAULT now()
        ) ENGINE = ReplacingMergeTree(updated_at)
        ORDER BY (visit_id, patient_id)
        """,
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.batch_visits (
            visit_id UInt64,
            patient_id String,
            visit_date Date,
            author Nullable(String),
            raw_comment Nullable(String),
            is_empty_visit UInt8,
            total_sum Decimal(12, 2),
            source_layer String DEFAULT 'batch',
            updated_at DateTime DEFAULT now()
        ) ENGINE = ReplacingMergeTree(updated_at)
        ORDER BY (visit_id, patient_id)
        """,
        f"""
        CREATE VIEW IF NOT EXISTS {settings.CLICKHOUSE_DB}.v_all_visits AS
        SELECT
            t.visit_id AS visit_id,
            t.patient_id AS patient_id,
            t.visit_date AS visit_date,
            argMax(t.author, tuple(t.updated_at, if(t.source_layer = 'batch', 1, 0))) AS author,
            argMax(t.raw_comment, tuple(t.updated_at, if(t.source_layer = 'batch', 1, 0))) AS raw_comment,
            argMax(t.is_empty_visit, tuple(t.updated_at, if(t.source_layer = 'batch', 1, 0))) AS is_empty_visit,
            argMax(t.total_sum, tuple(t.updated_at, if(t.source_layer = 'batch', 1, 0))) AS total_sum,
            argMax(t.source_layer, tuple(t.updated_at, if(t.source_layer = 'batch', 1, 0))) AS source_layer,
            max(t.updated_at) AS latest_updated_at
        FROM (
            SELECT * FROM {settings.CLICKHOUSE_DB}.batch_visits
            UNION ALL
            SELECT * FROM {settings.CLICKHOUSE_DB}.rt_visits
        ) AS t
        GROUP BY t.visit_id, t.patient_id, t.visit_date
        """,
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.dim_patients (
            patient_id String,
            gender Nullable(String),
            first_visit_date Date,
            last_visit_date Date,
            total_visits UInt32,
            ltv_total Decimal(12, 2),
            updated_at DateTime DEFAULT now()
        ) ENGINE = ReplacingMergeTree(updated_at)
        ORDER BY patient_id
        """,
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.dim_doctors (
            doctor_id String,
            doctor_name_clean String,
            specialization Nullable(String)
        ) ENGINE = ReplacingMergeTree()
        ORDER BY doctor_id
        """,
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.dim_services (
            service_id String,
            service_name String,
            item_type String,
            category String
        ) ENGINE = ReplacingMergeTree()
        ORDER BY service_id
        """,
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.fact_visit_items (
            item_id UUID,
            visit_id UInt64,
            patient_id String,
            doctor_id String,
            service_id String,
            service_name String,
            service_category String DEFAULT 'Стоматология',
            doctor_name String,
            visit_date Date,
            qty Float64,
            price Decimal(10, 2),
            line_sum Decimal(12, 2)
        ) ENGINE = ReplacingMergeTree()
        ORDER BY (visit_date, patient_id, visit_id, service_id, item_id)
        """,
        f"""
        ALTER TABLE {settings.CLICKHOUSE_DB}.fact_visit_items MODIFY COLUMN IF EXISTS qty Float64
        """,
        f"ALTER TABLE {settings.CLICKHOUSE_DB}.fact_visit_items ADD COLUMN IF NOT EXISTS service_category String DEFAULT 'Стоматология'",
        f"""
        CREATE TABLE IF NOT EXISTS {settings.CLICKHOUSE_DB}.mart_patient_rfm (
            patient_id String,
            recency_days UInt32,
            frequency_count UInt32,
            monetary_sum Decimal(12, 2),
            rfm_segment String,
            calculated_at DateTime DEFAULT now()
        ) ENGINE = ReplacingMergeTree(calculated_at)
        ORDER BY patient_id
        """,
    ]
    for stmt in statements:
        client.command(stmt)
