import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.db.clickhouse import ensure_clickhouse_schema
from app.db.postgres import Base, SessionLocal, engine
from app.routers import analytics, auth, call_center, ingest, offers, patients, system, users
from app.services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Ensure PostgreSQL and ClickHouse are ready and seeded
    for attempt in range(15):
        try:
            Base.metadata.create_all(bind=engine)
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE patients_profile ALTER COLUMN phone DROP NOT NULL;"))
                conn.execute(text("ALTER TABLE ai_offers ADD COLUMN IF NOT EXISTS recommended_action VARCHAR(32) NOT NULL DEFAULT 'call';"))
                conn.execute(text("ALTER TABLE ai_offers ADD COLUMN IF NOT EXISTS priority VARCHAR(16) NOT NULL DEFAULT 'medium';"))
                conn.execute(text("ALTER TABLE ai_offers ADD COLUMN IF NOT EXISTS ai_rationale TEXT;"))
                conn.execute(text("ALTER TABLE call_tasks ADD COLUMN IF NOT EXISTS recommended_action VARCHAR(32) NOT NULL DEFAULT 'call';"))
                conn.execute(text("ALTER TABLE call_tasks ADD COLUMN IF NOT EXISTS priority VARCHAR(16) NOT NULL DEFAULT 'medium';"))
                conn.execute(text("ALTER TABLE call_tasks ADD COLUMN IF NOT EXISTS ai_rationale TEXT;"))
                conn.execute(text("ALTER TABLE call_tasks ADD COLUMN IF NOT EXISTS message_text TEXT;"))
            ensure_clickhouse_schema()
            db = SessionLocal()
            try:
                seed_initial_data(db)
            finally:
                db.close()
            break
        except Exception as exc:
            if attempt == 14:
                raise exc
            time.sleep(2)
    yield


app = FastAPI(
    title="Ильфа AI-CRM API",
    version="1.0.0",
    description="Платформа аналитики, AI-персонализации (152-ФЗ) и колл-центра сети клиник «Ильфа»",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ilfa-ai-crm-backend"}


app.include_router(auth.router, prefix="/api/v1")
app.include_router(users.router, prefix="/api/v1")
app.include_router(ingest.router, prefix="/api/v1")
app.include_router(patients.router, prefix="/api/v1")
app.include_router(offers.router, prefix="/api/v1")
app.include_router(call_center.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(system.router, prefix="/api/v1")
