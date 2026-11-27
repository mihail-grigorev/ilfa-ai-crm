# Архитектура «Ильфа AI-CRM» (C4 Model)

Данный раздел содержит полное описание архитектуры платформы **«Ильфа AI-CRM»** для сети стоматологических клиник «Ильфа», оформленное по методологии **C4 Model** (Levels 1–4) и дополненное диаграммами бизнес-процессов (BPMN), моделью данных (ER) и диаграммой последовательности (UML Sequence).

## Уровни C4 Model

| Уровень | Название | Документ | Исходник / Графика |
| :--- | :--- | :--- | :--- |
| **Level 1** | System Context (Системный контекст) | [level1-context.md](c4/level1-context.md) | [PNG](c4/assets/c4-level1-context.png) · [PUML](c4/puml/level1-context.puml) |
| **Level 2** | Containers (Контейнеры, Lambda Architecture) | [level2-containers.md](c4/level2-containers.md) | [PNG](c4/assets/c4-level2-containers.png) · [PUML](c4/puml/level2-containers.puml) |
| **Level 3** | Components (Компоненты ключевых сервисов) | [level3-components.md](c4/level3-components.md) | [Core API](c4/puml/level3-core-api.puml) · [Speed](c4/puml/level3-speed-consumer.puml) · [Batch](c4/puml/level3-batch-etl.puml) · [Desktop](c4/puml/level3-desktop-watcher.puml) · [Gateway](c4/puml/level3-omnichannel-gateway.puml) |
| **Level 4** | Data & Flows (Serving Layer ER + Sequence) | [level4-data-and-flows.md](c4/level4-data-and-flows.md) | [ER PNG](../diagrams/er/er-serving-layer.png) · [Sequence PNG](../diagrams/uml/sequence-visit-to-offer.png) |

## Ключевые архитектурные решения (ADR-резюме)

1. **Интеграция без API с Легаси МИС «Ильфа» через File Watcher + SHA-256:**
   Облачная МИС клиники не предоставляет открытого REST API. Единственный канал выгрузки данных — локальные `.xls`-карточки визитов, выгружаемые администратором. Desktop App включает локальный `File Watcher`, который автоматически подхватывает новые файлы и отправляет их в `Core & Ingestion API` с дедупликацией по SHA-256 и архивацией оригинала в `MinIO (S3)`.

2. **Lambda-архитектура (Batch + Speed Layer):**
   - **Speed Layer (`Python / Spark Streaming`):** обрабатывает каждый новый `.xls` в реальном времени по событию Kafka `visits.raw`, пишет оперативные данные в `ClickHouse (rt_visits)`, запускает PII Guard и генерацию черновиков офферов/флагов в `PostgreSQL`.
   - **Batch Layer (`Apache Airflow + PySpark`):** еженощно пересчитывает полный архив `.xls` и Parquet из `MinIO`, выполняет очистку справочников врачей/услуг, расчёт `RFM` и `LTV`, формирует `batch_visits` в `ClickHouse` и синхронизирует профили с `PostgreSQL`.
   - **Serving Layer (`ClickHouse + PostgreSQL`):** представление `v_all_visits` объединяет `batch_visits` и `rt_visits`, обеспечивая одновременно актуальность в реальном времени и историческую согласованность.

3. **Контур безопасности 152-ФЗ (PII Guard + Local Ollama / Fallback Gemini):**
   - Персональные данные (ФИО, телефоны, заметки администратора) хранятся исключительно в локальном OLTP-контуре (`PostgreSQL`).
   - Перед любым обращением к LLM модуль **PII Guard** удаляет/маскирует персональные данные (`anonymized_prompt`).
   - Основной инференс выполняется на локальной **Ollama**; облачный **Gemini** используется только как fallback при гарантированном отсутствии PII.

4. **Human-in-the-Loop и защита лояльности (DND):**
   - При обнаружении флага `Do Not Disturb` (`do_not_disturb_until`) контакт блокируется в `PostgreSQL` без создания рассылки.
   - Сгенерированные AI-офферы и скрипты звонков создаются в статусе `Draft` и попадают в `Kafka [offers.approved]` только после ручного одобрения маркетологом (`POST /offers/{id}/approve`).
