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
│   ├── ER-DIAGRAM.png             # ER-диаграмма ClickHouse и PostgreSQL
│   ├── UML_Sequence.png           # Sequence-диаграмма пути визита № 104927.xls
│   ├── level2b.bpmn / level2b.png # Текущий процесс и превью
│   └── level3a.bpmn / level3a.png # Процесс до внедрения CRM и превью
└── code/                          # C4 Level 4 — Реализация приложения
    ├── backend/                   # FastAPI, Auth/RBAC, PII Guard (152-ФЗ), ETL, Exports
    ├── frontend/                  # React + Vite + Tailwind + Electron (chokidar File Watcher)
    ├── docker-compose.yml         # PostgreSQL 16, ClickHouse, Backend, Frontend
    ├── .env.example               # Шаблон переменных окружения
    └── CHECKLIST.md               # План реализации и журнал проверок
```

---

## Архитектура (C4 Model)

### 1. System Context (`context/`)
Контекст показывает роли сотрудников клиники и взаимодействия платформы с легаси МИС, локальной LLM Ollama, резервным Gemini API и почтовым сервисом SMTP. Администратор переносит выгрузку Excel из МИС в CRM. Оператор сам связывается с пациентом и при согласии вносит запись в МИС.

![System Context Diagram (C4 Level 1)](context/level1.png)

### 2. Container Diagram (`container/`)
Декомпозиция системы по **Lambda-архитектуре**:
- **Ingestion & Edge:** Electron с File Watcher и веб-приложение загружают файлы через FastAPI. API сохраняет исходник в MinIO, а задание и запись для публикации — в PostgreSQL.
- **Speed Layer:** Python-обработчик публикует `visits.raw` и `offers.approved` в Kafka. Он читает `visits.raw`, разбирает файлы из MinIO, пишет визиты в `rt_visits` и обновляет профили, DND и черновики в PostgreSQL.
- **Batch Layer:** Airflow запускает PySpark в 02:00 по Москве. Расчёт берёт снимок `v_all_visits`, использует временный Parquet в MinIO и обновляет пакетный слой, RFM и LTV.
- **Serving & Workspaces:** ClickHouse и PostgreSQL обслуживают CRM 360°, модерацию и колл-центр. Superset в отдельном Docker-проекте читает агрегированные витрины. Оператор связывается с пациентом и при согласии записывает его в МИС вручную.

![Container Diagram (C4 Level 2)](container/level2.png)

### 3. Детальные схемы и процессы (`component/`)
- **ER-модель ClickHouse и PostgreSQL** ([`component/ER-DIAGRAM.png`](component/ER-DIAGRAM.png))
- **UML Sequence** ([`component/UML_Sequence.png`](component/UML_Sequence.png))
- **BPMN 2.0 процессы:** [`component/level3a.bpmn`](component/level3a.bpmn) (`AS-IS`) → [`component/level2b.bpmn`](component/level2b.bpmn) (текущая реализация)

![ER-диаграмма Serving Layer](component/ER-DIAGRAM.png)

![Sequence Diagram](component/UML_Sequence.png)

![BPMN текущей реализации](component/level2b.png)

[Превью процесса AS-IS](component/level3a.png)

---

### 4. Веб-приложение и Electron Desktop (`code/`)

#### Запуск серверной части и веб-версии (Docker)
```bash
cd code
docker compose up -d --build
```
- **Frontend UI:** http://localhost:3000
- **Backend Swagger (`/docs`):** http://localhost:18000/docs
- **PostgreSQL:** `localhost:15432` (`ilfa_crm`)
- **ClickHouse HTTP:** `localhost:8123` (`ilfa_dwh`)

#### Запуск Desktop-приложения (Electron + `chokidar` File Watcher)
```bash
cd code/frontend
npm install
npm run electron:start   # сборка и запуск в Electron
# или для разработки:
npm run electron:dev
```
При запуске Electron автоматически отслеживается папка `code/watch_folder` (`chokidar`): новые `.xls`, `.xlsx` и `.zip`-архивы отправляются на `POST http://localhost:18000/api/v1/ingest` после входа администратора или руководителя (до входа файлы ставятся в очередь). Также поддерживается массовая загрузка `.zip`-архивов и нескольких файлов через Drag-and-Drop.

#### Демо-аккаунты (пароль для всех: `ilfa2026`)
| Роль | Email | Доступные разделы |
| :--- | :--- | :--- |
| Администратор (`admin`) | `admin@ilfa.ru` | Загрузка `.xls`/`.zip`, Пациенты 360°, Пользователи |
| Оператор (`operator`) | `operator@ilfa.ru` | Пациенты 360°, Колл-центр (`.xlsx`) |
| Руководитель (`director`) | `director@ilfa.ru` | Модерация офферов, колл-центр, аналитика и финансовые отчёты (`.xlsx`) |

Чек-лист реализации и проверок: [`code/CHECKLIST.md`](code/CHECKLIST.md).

#### Ночной пересчёт RFM и LTV

Airflow запускает DAG `ilfa_nightly_rfm_ltv` ежедневно в 02:00 по Москве.
PySpark берёт согласованный снимок `v_all_visits`, использует временный Parquet в MinIO
и обновляет пакетный слой ClickHouse и показатели профилей в PostgreSQL.
Исходные выгрузки сохраняются в MinIO при импорте. Использование уже принятых визитов
позволяет включить историю, загруженную до появления MinIO.
Ручной пересчёт доступен через прежний API.

В локальном Docker Compose интерфейс Airflow по умолчанию доступен на http://127.0.0.1:18080. Порт можно изменить через `AIRFLOW_PORT` в `code/.env`.
Для ручной проверки запуска DAG используйте `docker compose exec airflow airflow dags trigger ilfa_nightly_rfm_ltv`.

При переходе оффера в `Approved` CRM ставит событие в очередь PostgreSQL
в той же транзакции. Обработчик публикует его в `offers.approved` с ключом
`offer_id`. Событие содержит `event_id`, `offer_id` и `approved_at`.
Потребители могут использовать `event_id` для дедупликации при повторной доставке.

#### Аналитика в Apache Superset

Superset запускается отдельным Compose-проектом со своей базой метаданных.
Пакет находится в `code/bi`. Примените `clickhouse.sql` к аналитической
базе CRM, а `postgres.sql` — к операционной. Дайте отдельным BI-учётным
записям право чтения представлений `bi_clinic_monthly`, `bi_rfm_segments`,
`bi.return_funnel` и `bi.return_summary`. Для PostgreSQL также требуется
`USAGE` на схему `bi`.

В каталоге `code/bi` скопируйте `.env.example` в `.env` и задайте свои
секреты и URI источников. Для подключения к CRM в том же Docker Engine
укажите имя её сети в `BI_CRM_NETWORK` или используйте `code_default`.

```bash
docker compose -p ilfa-bi -f compose.yml -f compose.local.yml up -d --build
docker compose -p ilfa-bi -f compose.yml -f compose.local.yml exec superset sh -c 'superset fab create-admin --username "$BI_ADMIN_USERNAME" --firstname Ilfa --lastname BI --email admin@ilfa.local --password "$BI_ADMIN_PASSWORD"'
docker compose -p ilfa-bi -f compose.yml -f compose.local.yml exec superset /app/.venv/bin/python /app/bootstrap.py
```

Интерфейс доступен на http://127.0.0.1:18089. Bootstrap создаёт или обновляет
три дашборда. Выручка в экономике основана на суммах зарегистрированных
визитов. Воронка показывает конверсию в запись и ожидаемую выручку по этим
записям. Для фактического ROI нужны данные об оплатах, связанных с офферами,
и о расходах кампании.

#### Финансовый классификатор v1.2

Классификатор поставляется вместе с backend. По умолчанию действует текущий
расчёт баланса. Для проверки на своих данных можно включить запись результатов
в теневом режиме. [Настройка классификатора](code/backend/FINANCE_SHADOW_MODE.md)

#### Регистрация и почта

На странице входа новый сотрудник выбирает роль оператора или администратора.
Для администратора задайте случайный код приглашения в
`REGISTRATION_ADMIN_INVITE` в локальном `code/.env` и передайте его сотруднику
по защищённому каналу. После изменения настроек пересоздайте контейнер backend.

По умолчанию Mailpit принимает письма в локальный тестовый ящик
http://127.0.0.1:8025. Для доставки во внешние ящики укажите в `code/.env`
настройки почтового провайдера `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`,
`SMTP_PASSWORD` и разрешённый адрес отправителя `SMTP_FROM`.
Для порта 465 приложение использует TLS, для порта 587 — STARTTLS.
