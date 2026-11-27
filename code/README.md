# C4 Level 4 — Code, Data Model & Process Flows

На четвёртом уровне зафиксированы детальные артефакты реализации (без прикладного кода): физическая схема данных **Serving Layer** (`ClickHouse` + `PostgreSQL`), диаграмма последовательности обработки визита и модели бизнес-процессов **BPMN 2.0** (`AS-IS` → `TO-BE`).

---

## 1. ER-диаграмма Serving Layer (`ClickHouse` & `PostgreSQL`)

![ER-диаграмма Serving Layer](er-serving-layer.png)

> Исходник PlantUML: [er-serving-layer.puml](er-serving-layer.puml)

### Разделение контуров хранения

| База данных | Роль | Таблицы / Представления | Ключевое правило |
| :--- | :--- | :--- | :--- |
| **ClickHouse** | OLAP / Batch + RT Views | `dim_patients`, `v_all_visits` (`batch_visits + rt_visits`), `mart_patient_rfm`, `dim_doctors`, `dim_services`, `fact_visit_items` | Хранит обезличенную аналитическую модель (без ФИО и телефонов), оптимизированную для SQL-витрин Superset и RFM-агрегаций. |
| **PostgreSQL** | OLTP / App CRM State | `patients_profile`, `patient_flags`, `ai_offers`, `export_logs` | Хранит персональные данные (152-ФЗ), извлечённые AI-флаги (`do_not_disturb_until`, `needs_hygiene`, `unfinished_treatment`), жизненный цикл офферов (`Draft` → `Approved` → `Sent`) и аудит экспортов. Связь с ClickHouse — по `patient_id`. |

```mermaid
erDiagram
    dim_patients {
        String patient_id PK
        Nullable_String gender
        Date first_visit_date
        Date last_visit_date
        UInt32 total_visits
        Decimal ltv_total
    }

    v_all_visits {
        UInt64 visit_id PK
        String patient_id FK
        Date visit_date
        Nullable_String author
        Nullable_String raw_comment
        UInt8 is_empty_visit
        Decimal total_sum
        Enum source_layer
        DateTime updated_at
    }

    mart_patient_rfm {
        String patient_id PK
        UInt32 recency_days
        UInt32 frequency_count
        Decimal monetary_sum
        String rfm_segment
        DateTime calculated_at
    }

    dim_doctors {
        String doctor_id PK
        String doctor_name_clean
        Nullable_String specialization
    }

    dim_services {
        String service_id PK
        String service_name
        Enum item_type
        String category
    }

    fact_visit_items {
        UUID item_id PK
        UInt64 visit_id FK
        BIGINT patient_visit_id FK
        String doctor_id FK
        String service_id FK
        Date visit_date
        UInt16 qty
        Decimal price
        Decimal line_sum
    }

    patients_profile {
        VARCHAR patient_id PK
        VARCHAR last_name
        VARCHAR first_name
        VARCHAR phone
        VARCHAR gender
        VARCHAR rfm_segment
        NUMERIC ltv_total
        TEXT admin_notes
        TIMESTAMP updated_at
    }

    patient_flags {
        UUID flag_id PK
        VARCHAR patient_id FK
        BIGINT source_visit_id
        DATE do_not_disturb_until
        BOOLEAN needs_hygiene
        BOOLEAN unfinished_treatment
        NUMERIC financial_balance
        VARCHAR inferred_context
        TIMESTAMP extracted_at
    }

    ai_offers {
        UUID offer_id PK
        VARCHAR patient_id FK
        VARCHAR llm_provider
        TEXT anonymized_prompt
        TEXT offer_text
        TEXT call_script
        VARCHAR channel
        VARCHAR status
        TIMESTAMP created_at
        TIMESTAMP approved_at
    }

    export_logs {
        UUID export_id PK
        VARCHAR report_type
        VARCHAR created_by_role
        INT rows_count
        VARCHAR file_path
        TIMESTAMP created_at
    }

    dim_patients ||--o{ v_all_visits : "has"
    dim_patients ||--|| mart_patient_rfm : "aggregated_in"
    v_all_visits ||--o{ fact_visit_items : "contains"
    dim_doctors ||--o{ fact_visit_items : "performed_by"
    dim_services ||--o{ fact_visit_items : "includes"

    dim_patients ||..|| patients_profile : "Sync by patient_id"
    patients_profile ||--o{ patient_flags : "has_flags"
    patients_profile ||--o{ ai_offers : "receives"
```

---

## 2. Sequence Diagram — Путь визита «№ 104927.xls» от папки до оффера

![Sequence Diagram](sequence-visit-to-offer.png)

> Исходник PlantUML: [sequence-visit-to-offer.puml](sequence-visit-to-offer.puml)

```mermaid
sequenceDiagram
    autonumber
    actor Staff as Сотрудник
    participant Watcher as Desktop App (File Watcher)
    participant API as FastAPI Backend
    database DB as ClickHouse + PostgreSQL
    queue Bus as MinIO (S3) + Kafka
    participant Speed as Speed Consumer + PII Guard
    participant LLM as Ollama LLM (152-ФЗ)
    participant Gateway as Gateway (Bot / .xlsx)

    Note over Staff, Gateway: 1. Ingestion: Авто-подхват .xls (Администратор)
    Staff->>Watcher: Выгружает .xls в папку
    Watcher->>API: POST /ingest (.xls)
    API->>API: Валидация + SHA-256
    API->>Bus: MinIO (.xls) + Kafka [visits.raw]
    API-->>Watcher: 202 Accepted

    Note over Staff, Gateway: 2. Speed Layer & AI-анализ (Реалтайм)
    Bus->>Speed: Событие [visits.raw] + .xls
    activate Speed
    Speed->>Speed: Парсинг .xls + PII Guard (без ФИО)
    Speed->>DB: Запись в ClickHouse (rt_visits)
    Speed->>LLM: Обезличенный профиль и комментарий
    LLM-->>Speed: JSON: флаги (DND / коронки) + оффер
    alt Флаг Do Not Disturb
        Speed->>DB: Блокировка контакта (PostgreSQL)
    else Триггер возврата активен
        Speed->>DB: Сохранить флаги + оффер (Draft)
    end
    deactivate Speed

    Note over Staff, Gateway: 3. Модерация и отправка (Маркетолог)
    Staff->>Watcher: Открывает очередь офферов
    Watcher->>API: GET /offers?status=Draft
    API->>DB: Офферы + подстановка ФИО
    DB-->>API: Карточка 360° и черновик
    API-->>Watcher: Отобразить оффер
    Staff->>Watcher: Нажимает «Одобрить»
    Watcher->>API: POST /offers/{id}/approve
    API->>DB: status = 'Approved'
    API->>Bus: Kafka [offers.approved]
    Bus->>Gateway: Событие [offers.approved]
    Gateway->>DB: Отправка (Bot / .xlsx) -> status = 'Sent'
```

---

## 3. Бизнес-процессы BPMN 2.0 (`AS-IS` → `TO-BE`)

| Файл | Процесс | Участники (дорожки) | Ключевая суть |
| :--- | :--- | :--- | :--- |
| [as-is-process.bpmn](as-is-process.bpmn) | **AS-IS** | Маркетолог, Администратор, Легаси МИС | Ручная выгрузка `.xls`, сбор базы без анализа истории и комментариев, массовая спам-рассылка, потеря пациентов. |
| [to-be-process.bpmn](to-be-process.bpmn) | **TO-BE** | Администратор / МИС, Lambda DE, AI & Security (152-ФЗ), Маркетолог, Оператор колл-центра | File Watcher → Lambda-ветвление (`Batch` + `Speed`) → PII Guard + Ollama → DND / триггеры → Human-in-the-Loop модерация → VIP-обзвон или мессенджеры → запись в МИС и ROI в Superset. |
