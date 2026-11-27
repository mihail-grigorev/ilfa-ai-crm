# Ильфа AI-CRM

**«Ильфа AI-CRM»** — Lambda-платформа аналитики, 360°-профилирования пациентов и AI-персонализации повторных визитов для сети стоматологических клиник **«Ильфа»**.

---

## Структура репозитория (C4 Model)

```text
.
├── README.md
├── .gitignore
├── context/                       # C4 Level 1 — System Context
│   └── level1.png                 # Системный контекст «Ильфа AI-CRM»
├── container/                     # C4 Level 2 — Container Diagram
│   └── level2.png                 # Контейнеры (Lambda Architecture)
├── component/                     # Детальные схемы, потоки и процессы
│   ├── ER-DIAGRAM.png             # ER-диаграмма Serving Layer (ClickHouse + PostgreSQL)
│   ├── UML_Sequence.png           # Sequence-диаграмма пути визита № 104927.xls
│   ├── level2b.bpmn               # Бизнес-процесс TO-BE (BPMN 2.0)
│   └── level3a.bpmn               # Бизнес-процесс AS-IS (BPMN 2.0)
└── code/                          # Исходный код (резерв под реализацию)
```

---

## Архитектура (C4 Model)

### 1. System Context (`context/`)
Определяет границы платформы **«Ильфа AI-CRM»**, внутренних пользователей (**Администратор**, **Маркетолог**, **Оператор колл-центра**, **Руководитель**), внешнего актора (**Пациент**) и внешние системы (**Легаси МИС «Ильфа»** без API, **Каналы связи и телефония**, локальную LLM **Ollama** в контуре 152-ФЗ и облачную LLM **Gemini** как fallback без PII).

![System Context Diagram (C4 Level 1)](context/level1.png)

### 2. Container Diagram (`container/`)
Декомпозиция системы по **Lambda-архитектуре**:
- **Ingestion & Edge:** `Desktop App + File Watcher` (Electron/Tauri, React) → `Core & Ingestion API` (Python, FastAPI) → `MinIO (S3)` + `Apache Kafka` (`visits.raw`, `offers.approved`).
- **Speed Layer:** `Speed Consumer` (Python / Spark Streaming) — парсинг одиночного `.xls`, запись в `ClickHouse (rt_visits)`, `PII Guard` (152-ФЗ), вызов LLM, сохранение флагов `Do Not Disturb` и черновиков `Draft` в `PostgreSQL`.
- **Batch Layer:** `Apache Airflow` + `PySpark` — ночной пересчёт всех `.xls` / Parquet, расчёт `RFM` и `LTV`, обновление `batch_visits` в `ClickHouse` и профилей в `PostgreSQL`.
- **Serving & Delivery:** `ClickHouse` (OLAP), `PostgreSQL` (OLTP), `Apache Superset` (BI-дашборды), `Omnichannel Gateway` (Python, `aiogram`).

![Container Diagram (C4 Level 2)](container/level2.png)

### 3. Детальные схемы и процессы (`component/`)
- **ER-модель Serving Layer** ([`component/ER-DIAGRAM.png`](component/ER-DIAGRAM.png)):
  - **ClickHouse (OLAP):** `dim_patients`, `v_all_visits` (`batch_visits + rt_visits`), `mart_patient_rfm`, `dim_doctors`, `dim_services`, `fact_visit_items`.
  - **PostgreSQL (OLTP):** `patients_profile` (связь по `patient_id`), `patient_flags`, `ai_offers`, `export_logs`.
- **UML Sequence** ([`component/UML_Sequence.png`](component/UML_Sequence.png)): сквозной путь визита `№ 104927.xls` от выгрузки в папку до модерации (`Draft` → `Approved`) и отправки (`Sent`).
- **BPMN 2.0 процессы:** [`component/level3a.bpmn`](component/level3a.bpmn) (`AS-IS`) → [`component/level2b.bpmn`](component/level2b.bpmn) (`TO-BE`).

![ER-диаграмма Serving Layer](component/ER-DIAGRAM.png)

![Sequence Diagram](component/UML_Sequence.png)

### 4. Исходный код (`code/`)
Папка [`code/`](code/) зарезервирована под дальнейшую реализацию сервисов и на текущем этапе пуста.
