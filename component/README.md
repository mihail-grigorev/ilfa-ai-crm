# C4 Level 3 — Component Diagrams

На третьем уровне C4 Model раскрывается внутренняя компонентная структура пяти ключевых исполняемых контейнеров платформы **«Ильфа AI-CRM»**:

1. [Core & Ingestion API (`Python, FastAPI`)](#1-core--ingestion-api-fastapi) — [core-api.puml](core-api.puml)
2. [Speed Consumer & PII Guard (`Python / Spark Streaming`)](#2-speed-consumer--pii-guard-152-фз) — [speed-consumer.puml](speed-consumer.puml)
3. [Batch ETL Engine (`PySpark`)](#3-batch-etl-engine-pyspark) — [batch-etl.puml](batch-etl.puml)
4. [Desktop App + File Watcher (`Electron/Tauri, React`)](#4-desktop-app--file-watcher) — [desktop-watcher.puml](desktop-watcher.puml)
5. [Omnichannel Gateway (`Python, aiogram`)](#5-omnichannel-gateway) — [omnichannel-gateway.puml](omnichannel-gateway.puml)

---

## 1. Core & Ingestion API (FastAPI)

Отвечает за приём и дедупликацию сырых `.xls`, публикацию событий в Kafka, обслуживание карточки пациента 360°, модерацию офферов и генерацию `.xlsx` отчётов.

```mermaid
C4Component
    title Component Diagram (C4 Level 3) — Core & Ingestion API

    Container(desktop_app, "Desktop App + File Watcher", "Electron/Tauri, React", "UI и локальный наблюдатель")
    ContainerDb(minio, "Object Storage", "MinIO (S3)", "Сырые .xls и .xlsx")
    ContainerQueue(kafka, "Event Bus", "Apache Kafka", "visits.raw, offers.approved")
    ContainerDb(postgres, "Operational DB", "PostgreSQL", "Профили, флаги, офферы, логи")
    ContainerDb(clickhouse, "Analytical DWH", "ClickHouse", "Визиты, RFM, LTV")

    Container_Boundary(core_api, "Core & Ingestion API [Python, FastAPI]") {
        Component(auth_mw, "Auth & RBAC Middleware", "FastAPI / JWT", "Контроль доступа по ролям")
        Component(ingest_ctrl, "Ingestion Router", "POST /ingest", "Приём .xls, ответ 202 Accepted")
        Component(hash_dedup, "Validator & SHA-256 Deduplicator", "hashlib / openpyxl", "Валидация формата и дедупликация")
        Component(s3_adapter, "MinIO S3 Adapter", "boto3 / minio-py", "Загрузка и выгрузка объектов")
        Component(kafka_pub, "Kafka Event Producer", "aiokafka", "Публикация visits.raw и offers.approved")
        Component(crm_service, "CRM 360° Query Service", "SQLAlchemy + CH", "Объединение ПДн (PG) и аналитики (CH)")
        Component(moderation_ctrl, "Offers Moderation Controller", "REST API", "Очередь Draft и POST /offers/{id}/approve")
        Component(export_service, "Report & Call-List Exporter", "openpyxl / pandas", "Экспорт .xlsx и запись export_logs")
    }

    Rel(desktop_app, auth_mw, "REST / JSON")
    Rel(auth_mw, ingest_ctrl, "Загрузка .xls")
    Rel(auth_mw, crm_service, "Карточка 360°")
    Rel(auth_mw, moderation_ctrl, "Очередь офферов")
    Rel(auth_mw, export_service, "Экспорт .xlsx")

    Rel(ingest_ctrl, hash_dedup, "Проверка и SHA-256")
    Rel(hash_dedup, s3_adapter, "Сохранение оригинала")
    Rel(s3_adapter, minio, "PutObject")
    Rel(ingest_ctrl, kafka_pub, "Новое событие")
    Rel(kafka_pub, kafka, "visits.raw / offers.approved")

    Rel(crm_service, postgres, "ПДн, флаги, офферы")
    Rel(crm_service, clickhouse, "История визитов, RFM")
    Rel(moderation_ctrl, postgres, "status = Approved")
    Rel(moderation_ctrl, kafka_pub, "Триггер отправки")
    Rel(export_service, postgres, "Запись в export_logs")
    Rel(export_service, s3_adapter, "Архивация .xlsx")
```

---

## 2. Speed Consumer & PII Guard (152-ФЗ)

Выполняет потоковую обработку одиночного визита, изоляцию персональных данных согласно 152-ФЗ и AI-классификацию комментариев врача/администратора.

```mermaid
C4Component
    title Component Diagram (C4 Level 3) — Speed Consumer & PII Guard

    ContainerQueue(kafka, "Event Bus", "Apache Kafka", "Топик visits.raw")
    ContainerDb(minio, "Object Storage", "MinIO (S3)", "Сырые .xls")
    ContainerDb(clickhouse, "Analytical DWH", "ClickHouse", "rt_visits")
    ContainerDb(postgres, "Operational DB", "PostgreSQL", "patients_profile, patient_flags, ai_offers")
    System_Ext(ollama, "Локальная LLM (Ollama)", "Контур 152-ФЗ")
    System_Ext(gemini, "Облачная LLM (Gemini)", "Fallback без PII")

    Container_Boundary(speed_consumer, "Speed Consumer [Python / Spark Streaming]") {
        Component(kafka_sub, "Kafka Consumer", "aiokafka / Spark", "Чтение visits.raw")
        Component(xls_parser, "Single-Visit XLS Parser", "xlrd / openpyxl", "Парсинг 1 карточки визита")
        Component(rt_writer, "ClickHouse RT Writer", "clickhouse-connect", "Запись в rt_visits")
        Component(pii_guard, "PII Guard (152-ФЗ)", "Regex + NER", "Очистка и маскирование ФИО/телефонов")
        Component(llm_router, "LLM Client & Fallback Router", "httpx / JSON", "Ollama primary, Gemini fallback без PII")
        Component(rule_engine, "DND & Return Trigger Engine", "Domain Rules", "Оценка DND и триггеров возврата")
        Component(pg_writer, "PostgreSQL State Writer", "asyncpg / SQLAlchemy", "Запись флагов и Draft-офферов")
    }

    Rel(kafka, kafka_sub, "visits.raw")
    Rel(kafka_sub, xls_parser, "Ключ объекта S3")
    Rel(xls_parser, minio, "Чтение .xls")
    Rel(xls_parser, rt_writer, "Данные визита")
    Rel(rt_writer, clickhouse, "INSERT rt_visits")

    Rel(xls_parser, pii_guard, "Профиль + raw_comment")
    Rel(pii_guard, llm_router, "anonymized_prompt")
    Rel(llm_router, ollama, "Local REST")
    Rel(llm_router, gemini, "HTTPS (только без PII)")
    Rel(llm_router, rule_engine, "JSON: флаги + оффер")
    Rel(rule_engine, pg_writer, "DND / Draft оффер")
    Rel(pg_writer, postgres, "Upsert CRM State")
```

---

## 3. Batch ETL Engine (PySpark)

Запускается по расписанию `Apache Airflow` (ночные DAG-и) для полного пересчёта исторических данных, нормализации справочников и обновления витрин.

```mermaid
C4Component
    title Component Diagram (C4 Level 3) — Batch ETL Engine

    Container(orchestrator, "Orchestrator", "Apache Airflow", "Ночные DAG-и")
    ContainerDb(minio, "Object Storage", "MinIO (S3)", "Сырые .xls и Parquet")
    ContainerDb(clickhouse, "Analytical DWH", "ClickHouse", "batch_visits, dim_*, fact_visit_items, mart_patient_rfm")
    ContainerDb(postgres, "Operational DB", "PostgreSQL", "patients_profile")

    Container_Boundary(batch_etl, "Batch ETL Engine [PySpark]") {
        Component(dag_entry, "Batch Job Runner", "SparkSubmitOperator", "Точка входа Airflow DAG")
        Component(raw_reader, "Raw XLS & Parquet Reader", "PySpark", "Массовое чтение архива из MinIO")
        Component(normalizer, "Cleaning & Entity Resolution", "PySpark DataFrames", "Очистка врачей, услуг и дедупликация")
        Component(rfm_calc, "RFM & LTV Aggregator", "PySpark Window", "Расчёт RFM-сегментов и LTV")
        Component(ch_loader, "ClickHouse Batch Loader", "CH Spark Connector", "Обновление batch_visits и витрин")
        Component(pg_sync, "CRM Profile Syncer", "JDBC / psycopg", "Sync rfm_segment и ltv_total")
    }

    Rel(orchestrator, dag_entry, "Запуск DAG")
    Rel(dag_entry, raw_reader, "Параметры батча")
    Rel(raw_reader, minio, "Чтение .xls / Parquet")
    Rel(raw_reader, normalizer, "Raw DataFrames")
    Rel(normalizer, rfm_calc, "Очищенные факты")
    Rel(rfm_calc, ch_loader, "Витрины и измерения")
    Rel(rfm_calc, pg_sync, "Агрегаты по patient_id")
    Rel(ch_loader, clickhouse, "Запись Batch Views")
    Rel(pg_sync, postgres, "Sync patients_profile")
```

---

## 4. Desktop App + File Watcher

Клиентское приложение для сотрудников клиники, объединяющее фоновый агент синхронизации `.xls` и рабочие места четырёх ролей.

```mermaid
C4Component
    title Component Diagram (C4 Level 3) — Desktop App + File Watcher

    Person(admin, "Администратор", "Выгружает .xls из МИС")
    Person(marketer, "Маркетолог", "Модерирует офферы")
    Person(operator, "Оператор колл-центра", "Обзвон VIP и заявки")
    Person(director, "Руководитель", "BI и финотчёты")

    System_Ext(legacy_mis, "Легаси МИС «Ильфа»", "Локальная папка .xls")
    Container(core_api, "Core & Ingestion API", "Python, FastAPI", "REST API")
    Container(superset, "BI Platform", "Apache Superset", "Дашборды")

    Container_Boundary(desktop_app, "Desktop App + File Watcher [Electron/Tauri, React]") {
        Component(watcher, "Local File Watcher", "Rust notify / Chokidar", "Мониторинг папки и локальная очередь")
        Component(uploader, "Ingestion Sync Client", "HTTP Multipart", "Отправка .xls на /ingest")
        Component(crm_ui, "CRM 360° Workspace", "React UI", "Карточка пациента и флаги")
        Component(moderation_ui, "Offer Moderation Queue", "React UI", "Проверка и одобрение Draft-офферов")
        Component(calllist_ui, "Call-Center & Export View", "React UI", "Листы обзвона, скрипты и .xlsx")
        Component(bi_embed, "Embedded BI Frame", "WebView / Guest Token", "Просмотр отчётов Superset")
    }

    Rel(admin, legacy_mis, "Выгрузка .xls")
    Rel(legacy_mis, watcher, "Новый файл .xls")
    Rel(watcher, uploader, "Передача файла")
    Rel(uploader, core_api, "POST /ingest")

    Rel(marketer, crm_ui, "Профиль 360°")
    Rel(marketer, moderation_ui, "Одобрение офферов")
    Rel(operator, calllist_ui, "Заявки и скрипты")
    Rel(director, bi_embed, "Дашборды ROI/LTV")

    Rel(crm_ui, core_api, "REST / JSON")
    Rel(moderation_ui, core_api, "GET/POST /offers")
    Rel(calllist_ui, core_api, "Экспорт .xlsx")
    Rel(bi_embed, superset, "HTTPS")
```

---

## 5. Omnichannel Gateway

Шлюз доставки одобренных офферов во внешние каналы коммуникации и приёма входящих откликов пациентов.

```mermaid
C4Component
    title Component Diagram (C4 Level 3) — Omnichannel Gateway

    ContainerQueue(kafka, "Event Bus", "Apache Kafka", "Топик offers.approved")
    ContainerDb(postgres, "Operational DB", "PostgreSQL", "ai_offers, patients_profile, patient_flags")
    System_Ext(channels, "Каналы связи и телефония", "Telegram, WhatsApp, SMS, Телефония")

    Container_Boundary(gateway, "Omnichannel Gateway [Python, aiogram]") {
        Component(approved_sub, "Approved Offers Consumer", "aiokafka", "Подписка на offers.approved")
        Component(channel_router, "Channel & VIP Router", "Routing Rules", "Выбор канала и финальная проверка DND")
        Component(tg_adapter, "Telegram Bot Adapter", "aiogram", "Отправка офферов в Telegram")
        Component(msg_adapter, "WhatsApp / SMS Adapter", "REST Client", "Отправка через провайдеров")
        Component(webhook_rx, "Inbound Reply Receiver", "Webhook API", "Приём откликов пациентов")
        Component(status_updater, "Offer & Lead State Updater", "asyncpg", "Обновление статуса (Sent / Replied)")
    }

    Rel(kafka, approved_sub, "offers.approved")
    Rel(approved_sub, channel_router, "offer_id + канал")
    Rel(channel_router, postgres, "Проверка DND и контакта")
    Rel(channel_router, tg_adapter, "Telegram")
    Rel(channel_router, msg_adapter, "WhatsApp / SMS")
    Rel(tg_adapter, channels, "Сообщение")
    Rel(msg_adapter, channels, "Сообщение")
    Rel(channels, webhook_rx, "Отклик / Заявка")
    Rel(tg_adapter, status_updater, "status = Sent")
    Rel(msg_adapter, status_updater, "status = Sent")
    Rel(webhook_rx, status_updater, "Новая заявка")
    Rel(status_updater, postgres, "UPDATE ai_offers")
```
