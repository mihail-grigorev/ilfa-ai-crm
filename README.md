# Ильфа AI-CRM

**«Ильфа AI-CRM»** — платформа аналитики, 360°-профилирования пациентов и AI-персонализации повторных визитов для сети стоматологических клиник **«Ильфа»**, построенная на базе **Lambda-архитектуры** и защищённого **152-ФЗ LLM-контура**.

---

## Бизнес-контекст и решаемая проблема

Сеть клиник использует облачную **Легаси МИС «Ильфа»** без открытого API. В процессе **AS-IS** выгрузка визитов (`.xls`) выполнялась вручную, база контактов собиралась без анализа истории лечения и комментариев врачей, а массовые рассылки приводили к потере пациентов и негативу.

В целевой архитектуре **TO-BE** платформа:
1. Автоматически подхватывает выгружаемые `.xls`-карточки через **Desktop App + File Watcher** (`SHA-256` дедупликация, архивация в `MinIO`).
2. Разделяет поток на **Speed Layer** (реалтайм-обработка визита, `PII Guard`, извлечение флагов и генерация `Draft`-офферов) и **Batch Layer** (ночной пересчёт `RFM` и `LTV` в `PySpark` + `Airflow`).
3. Изолирует персональные данные в соответствии с **152-ФЗ** (локальная `Ollama`, облачная `Gemini` только как fallback без PII).
4. Обеспечивает **Human-in-the-Loop** модерацию офферов маркетологом и умную маршрутизацию: листы обзвона с AI-скриптами для VIP / сложного лечения и омниканальную отправку (`Telegram Bot`, `WhatsApp`, `SMS`) для массовых сегментов с защитой от спама (`Do Not Disturb`).

---

## Структура репозитория

```text
.
├── README.md
├── .gitignore
└── docs/
    ├── architecture/
    │   ├── README.md                              # Обзор архитектуры и ключевые решения (ADR)
    │   └── c4/
    │       ├── level1-context.md                  # C4 Level 1: System Context
    │       ├── level2-containers.md               # C4 Level 2: Containers (Lambda Architecture)
    │       ├── level3-components.md               # C4 Level 3: Components (API, Speed, Batch, Desktop, Gateway)
    │       ├── level4-data-and-flows.md           # C4 Level 4: Serving Layer (ER) и Sequence Flow
    │       ├── assets/
    │       │   ├── c4-level1-context.png          # Схема C4 Level 1
    │       │   └── c4-level2-containers.png       # Схема C4 Level 2
    │       └── puml/                              # PlantUML-исходники всех уровней C4 (L1–L3)
    │           ├── level1-context.puml
    │           ├── level2-containers.puml
    │           ├── level3-core-api.puml
    │           ├── level3-speed-consumer.puml
    │           ├── level3-batch-etl.puml
    │           ├── level3-desktop-watcher.puml
    │           └── level3-omnichannel-gateway.puml
    └── diagrams/
        ├── bpmn/
        │   ├── README.md                          # Сравнение бизнес-процессов AS-IS и TO-BE
        │   ├── as-is-process.bpmn                 # BPMN 2.0: процесс AS-IS
        │   └── to-be-process.bpmn                 # BPMN 2.0: целевой процесс TO-BE
        ├── er/
        │   ├── er-serving-layer.png               # ER-диаграмма ClickHouse (OLAP) + PostgreSQL (OLTP)
        │   └── puml/er-serving-layer.puml         # PlantUML-исходник ER-диаграммы
        └── uml/
            ├── sequence-visit-to-offer.png        # Sequence-диаграмма пути визита № 104927.xls
            └── puml/sequence-visit-to-offer.puml  # PlantUML-исходник Sequence-диаграммы
```

---

## Архитектура (C4 Model)

| Уровень | Описание | Документация |
| :--- | :--- | :--- |
| **C4 Level 1 — System Context** | Границы системы, внутренние роли (Администратор, Маркетолог, Оператор колл-центра, Руководитель), Пациент и внешние системы (Легаси МИС, Ollama, Gemini, каналы связи). | [docs/architecture/c4/level1-context.md](docs/architecture/c4/level1-context.md) |
| **C4 Level 2 — Container Diagram** | Декомпозиция Lambda-платформы: Desktop/File Watcher, FastAPI, MinIO, Kafka, PySpark + Airflow (Batch), Speed Consumer, ClickHouse, PostgreSQL, Superset, Omnichannel Gateway. | [docs/architecture/c4/level2-containers.md](docs/architecture/c4/level2-containers.md) |
| **C4 Level 3 — Component Diagrams** | Внутренние компоненты `Core & Ingestion API`, `Speed Consumer & PII Guard`, `Batch ETL Engine`, `Desktop App + File Watcher` и `Omnichannel Gateway`. | [docs/architecture/c4/level3-components.md](docs/architecture/c4/level3-components.md) |
| **C4 Level 4 — Data & Flows** | Модель данных Serving Layer (`ClickHouse` + `PostgreSQL`) и Sequence-поток от выгрузки `.xls` до отправки оффера. | [docs/architecture/c4/level4-data-and-flows.md](docs/architecture/c4/level4-data-and-flows.md) |

Дополнительно: [Обзор архитектуры и ключевые решения](docs/architecture/README.md) · [Процессы BPMN (AS-IS → TO-BE)](docs/diagrams/bpmn/README.md).

---

## Технологический стек

| Слой | Технологии |
| :--- | :--- |
| **Desktop & File Watcher** | Electron / Tauri, React, локальный наблюдатель папки `.xls` |
| **Backend & Gateway** | Python, FastAPI, `aiogram` |
| **Streaming & Ingestion** | Apache Kafka (`visits.raw`, `offers.approved`), MinIO (S3) |
| **Batch ETL & Orchestration** | Apache Airflow, PySpark (Parquet, RFM, LTV) |
| **Speed Layer & AI (152-ФЗ)** | Python / Spark Streaming, PII Guard, Ollama (Local LLM), Gemini (Fallback без PII) |
| **Serving Layer (DWH & OLTP)** | ClickHouse (`batch_visits`, `rt_visits`, `v_all_visits`, витрины), PostgreSQL (профили 360°, DND, офферы) |
| **BI & Аналитика** | Apache Superset (экономика клиники, RFM, ROI) |

---

## Роли в системе

- **Администратор** — выгружает `.xls`-карточки визитов из Легаси МИС в отслеживаемую папку.
- **Маркетолог** — анализирует профили 360°, модерирует черновики офферов (`Draft` → `Approved`), выгружает `.xlsx`.
- **Оператор колл-центра** — обрабатывает входящие заявки и обзванивает VIP-пациентов по AI-скриптам, фиксируя запись в расписании МИС.
- **Руководитель** — контролирует финансовые отчёты, LTV, RFM-динамику и ROI возврата пациентов в Apache Superset.
