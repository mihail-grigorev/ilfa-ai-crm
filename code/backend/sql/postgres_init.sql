CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(255) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(32) NOT NULL CHECK (role IN ('admin', 'marketer', 'operator', 'director')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS patients_profile (
    patient_id VARCHAR(64) PRIMARY KEY,
    last_name VARCHAR(128) NOT NULL,
    first_name VARCHAR(128) NOT NULL,
    middle_name VARCHAR(128),
    phone VARCHAR(32),
    gender VARCHAR(16),
    rfm_segment VARCHAR(64) NOT NULL DEFAULT 'Новые',
    ltv_total NUMERIC(12, 2) NOT NULL DEFAULT 0,
    total_visits INT NOT NULL DEFAULT 0,
    last_visit_date DATE,
    admin_notes TEXT,
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS patient_flags (
    flag_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id VARCHAR(64) NOT NULL REFERENCES patients_profile(patient_id) ON DELETE CASCADE,
    source_visit_id BIGINT NOT NULL,
    do_not_disturb_until DATE,
    needs_hygiene BOOLEAN NOT NULL DEFAULT FALSE,
    unfinished_treatment BOOLEAN NOT NULL DEFAULT FALSE,
    financial_balance NUMERIC(10, 2) NOT NULL DEFAULT 0,
    inferred_context VARCHAR(500),
    extracted_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_offers (
    offer_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id VARCHAR(64) NOT NULL REFERENCES patients_profile(patient_id) ON DELETE CASCADE,
    source_visit_id BIGINT,
    llm_provider VARCHAR(32) NOT NULL DEFAULT 'fallback-rules',
    anonymized_prompt TEXT NOT NULL,
    offer_text TEXT NOT NULL,
    call_script TEXT NOT NULL,
    channel VARCHAR(32) NOT NULL DEFAULT 'call_center',
    recommended_action VARCHAR(32) NOT NULL DEFAULT 'call',
    priority VARCHAR(16) NOT NULL DEFAULT 'medium',
    ai_rationale TEXT,
    status VARCHAR(32) NOT NULL DEFAULT 'Draft' CHECK (status IN ('Draft', 'Approved', 'Rejected')),
    trigger_reason VARCHAR(255),
    estimated_revenue NUMERIC(12, 2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    approved_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS call_tasks (
    task_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    patient_id VARCHAR(64) NOT NULL REFERENCES patients_profile(patient_id) ON DELETE CASCADE,
    offer_id UUID REFERENCES ai_offers(offer_id) ON DELETE SET NULL,
    assigned_operator_id UUID REFERENCES users(id) ON DELETE SET NULL,
    reason VARCHAR(255) NOT NULL,
    financial_balance NUMERIC(10, 2) NOT NULL DEFAULT 0,
    recommended_action VARCHAR(32) NOT NULL DEFAULT 'call',
    priority VARCHAR(16) NOT NULL DEFAULT 'medium',
    ai_rationale TEXT,
    message_text TEXT,
    call_script TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'Новый' CHECK (status IN ('Новый', 'В работе', 'Не дозвон', 'Записан в МИС')),
    notes TEXT,
    expected_revenue NUMERIC(12, 2) NOT NULL DEFAULT 0,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS export_logs (
    export_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    report_type VARCHAR(64) NOT NULL,
    created_by_role VARCHAR(64) NOT NULL,
    created_by_email VARCHAR(255),
    rows_count INT NOT NULL DEFAULT 0,
    file_name VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ingest_logs (
    ingest_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,
    sha256 VARCHAR(64) UNIQUE NOT NULL,
    rows_processed INT NOT NULL DEFAULT 0,
    status VARCHAR(32) NOT NULL DEFAULT 'Processed',
    pipeline_steps TEXT NOT NULL,
    uploaded_by_email VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ingest_jobs (
    job_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    filename VARCHAR(255) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'queued',
    files_total INT NOT NULL DEFAULT 0,
    files_unpacked INT NOT NULL DEFAULT 0,
    files_parsed INT NOT NULL DEFAULT 0,
    files_duplicate INT NOT NULL DEFAULT 0,
    files_failed INT NOT NULL DEFAULT 0,
    visits_saved INT NOT NULL DEFAULT 0,
    ai_total INT NOT NULL DEFAULT 0,
    ai_completed INT NOT NULL DEFAULT 0,
    created_offers INT NOT NULL DEFAULT 0,
    dnd_blocked INT NOT NULL DEFAULT 0,
    steps TEXT NOT NULL DEFAULT '[]',
    error_message TEXT,
    uploaded_by_email VARCHAR(255),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW()
);
