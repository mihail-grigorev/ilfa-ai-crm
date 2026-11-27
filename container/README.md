# C4 Level 2 — Container Diagram (Lambda Architecture)

Диаграмма контейнеров детализирует внутреннее устройство **«Ильфа AI-CRM»** на базе **Lambda-архитектуры** (разделение на Speed Layer и Batch Layer с единым Serving Layer).

![Container Diagram (C4 Level 2)](container.png)

> Исходник PlantUML: [container.puml](container.puml)

## Mermaid-схема (`C4Container`)

```mermaid
C4Container
    title Container Diagram (C4 Level 2) — «Ильфа AI-CRM» (Lambda Architecture)

    Person(admin, "Администратор", "Выгружает .xls из МИС")
    Person(operator, "Оператор колл-центра", "Обзвон VIP, запись в МИС")
    Person(marketer, "Маркетолог", "Модерация офферов, .xlsx")
    Person(director, "Руководитель", "BI, LTV, ROI, финотчёты")
    System_Ext(legacy_mis, "Легаси МИС «Ильфа»", "Облачная МИС без API (.xls)")

    Container_Boundary(ilfa_crm, "Ильфа AI-CRM") {
        Container(desktop_app, "Desktop App + File Watcher", "Electron/Tauri, React", "Авто-подхват .xls, CRM 360°, .xlsx")
        Container(core_api, "Core & Ingestion API", "Python, FastAPI", "Приём .xls, REST API, экспорт .xlsx")
        Container(orchestrator, "Orchestrator", "Apache Airflow", "Ночные DAG-и пересчёта")
        ContainerDb(minio, "Object Storage", "MinIO (S3)", "Сырые .xls и Parquet")
        ContainerQueue(kafka, "Event Bus", "Apache Kafka", "visits.raw, offers.approved")
        Container(batch_etl, "Batch ETL Engine", "PySpark", "Парсинг всех .xls, RFM, LTV")
        Container(speed_consumer, "Speed Consumer", "Python / Spark Streaming", "Парсинг 1 .xls, PII Guard, NLP")
        Container(gateway, "Omnichannel Gateway", "Python, aiogram", "Отправка офферов, приём заявок")
        ContainerDb(clickhouse, "Analytical DWH", "ClickHouse", "batch_visits + rt_visits, витрины")
        ContainerDb(postgres, "Operational DB", "PostgreSQL", "Профили 360°, флаги DND, офферы")
        Container(superset, "BI Platform", "Apache Superset", "Дашборды: экономика, RFM, ROI")
    }

    System_Ext(llm_contour, "LLM-контур (152-ФЗ)", "Ollama (локально) / Gemini (без PII)")
    System_Ext(channels, "Каналы связи", "Telegram Bot, WhatsApp, SMS, Телефония")
    Person_Ext(patient, "Пациент", "Получает офферы и записывается")

    Rel(admin, legacy_mis, "Выгружает .xls")
    Rel(operator, legacy_mis, "Вносит запись")
    Rel(legacy_mis, desktop_app, "Папка .xls (File Watcher)")
    Rel(operator, desktop_app, "Заявки, листы обзвона")
    Rel(marketer, desktop_app, "CRM, модерация")
    Rel(director, desktop_app, "BI и финотчёты")

    Rel(desktop_app, core_api, "REST / JSON")
    Rel(core_api, minio, "Сырые .xls (S3)")
    Rel(core_api, kafka, "События (Kafka)")

    Rel(orchestrator, batch_etl, "Запуск DAG")
    Rel(minio, batch_etl, ".xls / Parquet")
    Rel(minio, speed_consumer, "Новый .xls")
    Rel(kafka, speed_consumer, "visits.raw")
    Rel(kafka, gateway, "offers.approved")

    Rel(batch_etl, clickhouse, "Batch Views")
    Rel(batch_etl, postgres, "Профили")
    Rel(speed_consumer, clickhouse, "RT-визиты")
    Rel(speed_consumer, postgres, "Флаги DND, Draft")
    Rel(speed_consumer, llm_contour, "Обезличенный текст")

    Rel(gateway, postgres, "Статусы заявок")
    Rel(gateway, channels, "Офферы / Заявки")
    Rel(channels, patient, "Сообщения / Звонок")
    Rel(clickhouse, superset, "Витрины (SQL)")
```

## Каталог контейнеров и ключевые архитектурные решения

| Контейнер | Технологии | Слой Lambda | Ответственность |
| :--- | :--- | :--- | :--- |
| **Desktop App + File Watcher** | Electron/Tauri, React | Client / Edge | Отслеживание локальной папки `.xls`, UI CRM 360°, экран модерации офферов, выгрузка `.xlsx`, доступ к BI. |
| **Core & Ingestion API** | Python, FastAPI | Ingestion / Serving API | Приём `.xls` (`POST /ingest`), валидация и SHA-256, загрузка в MinIO, публикация событий в Kafka, REST API для CRM и модерации. |
| **Object Storage** | MinIO (S3) | Storage (Bronze) | Иммутабельное хранилище сырых `.xls`, промежуточных Parquet и выгружаемых `.xlsx` отчётов. |
| **Event Bus** | Apache Kafka | Streaming Bus | Асинхронная шина событий с топиками `visits.raw` и `offers.approved`. |
| **Speed Consumer** | Python / Spark Streaming | Speed Layer | Оперативный парсинг 1 `.xls`, запись в `ClickHouse (rt_visits)`, PII Guard (152-ФЗ), NLP/генерация офферов через LLM, сохранение флагов DND и `Draft` в PostgreSQL. |
| **Orchestrator** | Apache Airflow | Orchestration | Планирование и контроль ночных DAG-ов пересчёта исторических данных и консистентности. |
| **Batch ETL Engine** | PySpark | Batch Layer | Массовый пересчёт всех `.xls` / Parquet, очистка справочников (`dim_doctors`, `dim_services`), расчёт `RFM` и `LTV`, обновление `batch_visits` и синхронизация с PostgreSQL. |
| **Analytical DWH** | ClickHouse | Serving Layer (OLAP) | Хранение фактов визитов (`batch_visits + rt_visits` через `v_all_visits`), измерений и RFM-витрин. |
| **Operational DB** | PostgreSQL | Serving Layer (OLTP) | Хранение ПДн (`patients_profile`), AI-флагов (`patient_flags`), очереди офферов (`ai_offers`) и логов выгрузок (`export_logs`). |
| **Omnichannel Gateway** | Python, aiogram | Delivery / Integration | Подписка на `offers.approved`, маршрутизация в Telegram/WhatsApp/SMS, приём откликов и обновление статусов заявок. |
| **BI Platform** | Apache Superset | Analytics / BI | Визуализация экономики клиники, когорт, RFM-сегментов и ROI кампаний возврата. |

### Архитектурные инварианты
1. **Интеграция без API:** единственный вход из Легаси МИС — локальная выгрузка `.xls`, перехватываемая `File Watcher` с проверкой `SHA-256`.
2. **Контур 152-ФЗ:** ПДн (ФИО, телефон, заметки) хранятся в `PostgreSQL`; в `ClickHouse` и в LLM (`Ollama` / fallback `Gemini`) попадают только обезличенные идентификаторы и очищенный текст.
3. **Human-in-the-Loop и DND:** офферы создаются в статусе `Draft`, блокируются при наличии `Do Not Disturb` и уходят в `offers.approved` только после одобрения маркетологом.
