# Ильфа AI-CRM

**«Ильфа AI-CRM»** — платформа аналитики, 360°-профилирования пациентов и AI-персонализации повторных визитов для сети стоматологических клиник **«Ильфа»**, спроектированная на базе **Lambda-архитектуры** и защищённого **152-ФЗ LLM-контура**.

---

## Бизнес-контекст и решаемая проблема

Сеть клиник использует облачную **Легаси МИС «Ильфа»** без открытого API. В процессе **AS-IS** выгрузка визитов (`.xls`) выполнялась вручную, база контактов собиралась без анализа истории лечения и комментариев врачей, а массовые рассылки приводили к потере пациентов и негативу.

В целевой архитектуре **TO-BE** платформа:
1. Автоматически подхватывает выгружаемые `.xls`-карточки через **Desktop App + File Watcher** (`SHA-256` дедупликация, архивация в `MinIO`).
2. Разделяет поток на **Speed Layer** (реалтайм-обработка визита, `PII Guard`, извлечение флагов и генерация `Draft`-офферов) и **Batch Layer** (ночной пересчёт `RFM` и `LTV` в `PySpark` + `Airflow`).
3. Изолирует персональные данные в соответствии с **152-ФЗ** (локальная `Ollama`, облачная `Gemini` только как fallback без PII).
4. Обеспечивает **Human-in-the-Loop** модерацию офферов маркетологом и маршрутизацию: листы обзвона с AI-скриптами для VIP / сложного лечения и омниканальную отправку (`Telegram Bot`, `WhatsApp`, `SMS`) для массовых сегментов с защитой от спама (`Do Not Disturb`).

---

## Структура репозитория (C4 Model)

Репозиторий организован строго по четырём уровням **C4 Model** (без прикладного кода — только архитектура):

```text
.
├── README.md
├── .gitignore
├── context/                               # C4 Level 1 — System Context
│   ├── README.md                          # Описание контекста, ролей и внешних систем + Mermaid
│   ├── context.png                        # Диаграмма C4 Level 1
│   └── context.puml                       # PlantUML-исходник Level 1
├── container/                             # C4 Level 2 — Containers (Lambda Architecture)
│   ├── README.md                          # Описание контейнеров, слоёв Lambda и ADR + Mermaid
│   ├── container.png                      # Диаграмма C4 Level 2
│   └── container.puml                     # PlantUML-исходник Level 2
├── component/                             # C4 Level 3 — Components
│   ├── README.md                          # Компонентные диаграммы 5 ключевых контейнеров + Mermaid
│   ├── core-api.puml                      # Core & Ingestion API (FastAPI)
│   ├── speed-consumer.puml                # Speed Consumer & PII Guard (152-ФЗ)
│   ├── batch-etl.puml                     # Batch ETL Engine (PySpark)
│   ├── desktop-watcher.puml               # Desktop App + File Watcher
│   └── omnichannel-gateway.puml           # Omnichannel Gateway (aiogram)
└── code/                                  # C4 Level 4 — Data Model, Sequence & BPMN Flows
    ├── README.md                          # ER-схема Serving Layer, Sequence и процессы AS-IS → TO-BE
    ├── er-serving-layer.png               # ER-диаграмма ClickHouse (OLAP) + PostgreSQL (OLTP)
    ├── er-serving-layer.puml              # PlantUML-исходник ER-диаграммы
    ├── sequence-visit-to-offer.png        # Sequence-диаграмма пути визита № 104927.xls
    ├── sequence-visit-to-offer.puml       # PlantUML-исходник Sequence-диаграммы
    ├── as-is-process.bpmn                 # BPMN 2.0: процесс AS-IS
    └── to-be-process.bpmn                 # BPMN 2.0: целевой процесс TO-BE
```

---

## Навигация по уровням C4 Model

| Уровень | Папка | Содержание |
| :--- | :--- | :--- |
| **Level 1 — Context** | [`context/`](context/README.md) | Границы «Ильфа AI-CRM», внутренние роли, Пациент, Легаси МИС, каналы связи, Ollama и Gemini. |
| **Level 2 — Container** | [`container/`](container/README.md) | Lambda-архитектура: Desktop/File Watcher, FastAPI, MinIO, Kafka, PySpark + Airflow, Speed Consumer, ClickHouse, PostgreSQL, Superset, Gateway. |
| **Level 3 — Component** | [`component/`](component/README.md) | Внутренние модули и зависимости `Core API`, `Speed Consumer`, `Batch ETL`, `Desktop App` и `Omnichannel Gateway`. |
| **Level 4 — Code / Data** | [`code/`](code/README.md) | Физическая ER-модель Serving Layer (`ClickHouse` + `PostgreSQL`), Sequence-поток визита и BPMN-процессы `AS-IS` → `TO-BE`. |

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
