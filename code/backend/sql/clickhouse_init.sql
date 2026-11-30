CREATE DATABASE IF NOT EXISTS ilfa_dwh;

CREATE TABLE IF NOT EXISTS ilfa_dwh.rt_visits (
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
ORDER BY (visit_id, patient_id);

CREATE TABLE IF NOT EXISTS ilfa_dwh.batch_visits (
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
ORDER BY (visit_id, patient_id);

CREATE VIEW IF NOT EXISTS ilfa_dwh.v_all_visits AS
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
    SELECT * FROM ilfa_dwh.batch_visits
    UNION ALL
    SELECT * FROM ilfa_dwh.rt_visits
) AS t
GROUP BY t.visit_id, t.patient_id, t.visit_date;

CREATE TABLE IF NOT EXISTS ilfa_dwh.dim_patients (
    patient_id String,
    gender Nullable(String),
    first_visit_date Date,
    last_visit_date Date,
    total_visits UInt32,
    ltv_total Decimal(12, 2),
    updated_at DateTime DEFAULT now()
) ENGINE = ReplacingMergeTree(updated_at)
ORDER BY patient_id;

CREATE TABLE IF NOT EXISTS ilfa_dwh.dim_doctors (
    doctor_id String,
    doctor_name_clean String,
    specialization Nullable(String)
) ENGINE = ReplacingMergeTree()
ORDER BY doctor_id;

CREATE TABLE IF NOT EXISTS ilfa_dwh.dim_services (
    service_id String,
    service_name String,
    item_type String,
    category String
) ENGINE = ReplacingMergeTree()
ORDER BY service_id;

CREATE TABLE IF NOT EXISTS ilfa_dwh.fact_visit_items (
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
ORDER BY (visit_date, patient_id, visit_id, service_id, item_id);

CREATE TABLE IF NOT EXISTS ilfa_dwh.mart_patient_rfm (
    patient_id String,
    recency_days UInt32,
    frequency_count UInt32,
    monetary_sum Decimal(12, 2),
    rfm_segment String,
    calculated_at DateTime DEFAULT now()
) ENGINE = ReplacingMergeTree(calculated_at)
ORDER BY patient_id;
