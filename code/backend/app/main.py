import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.db.clickhouse import ensure_clickhouse_schema
from app.db.postgres import Base, SessionLocal, engine
from app.routers import analytics, auth, call_center, ingest, offers, patients, system, users
from app.services.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_: FastAPI):
    for attempt in range(15):
        try:
            Base.metadata.create_all(bind=engine)
            with engine.begin() as conn:
                conn.execute(text("""
                    DO $$
                    BEGIN
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_constraint
                            WHERE conrelid = 'users'::regclass
                              AND conname = 'users_role_check'
                              AND pg_get_constraintdef(oid) NOT LIKE '%marketer%'
                        ) THEN
                            -- Keep account history while revoking access for the retired role.
                            UPDATE users SET role = 'operator', is_active = FALSE
                            WHERE role = 'marketer';
                            ALTER TABLE users DROP CONSTRAINT IF EXISTS users_role_check;
                            ALTER TABLE users ADD CONSTRAINT users_role_check
                                CHECK (role IN ('admin', 'operator', 'director'));
                        END IF;
                    END $$;
                """))
                conn.execute(text("ALTER TABLE users ADD COLUMN IF NOT EXISTS is_verified BOOLEAN NOT NULL DEFAULT TRUE;"))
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
    title="Ilfa One API",
    version="2.0.0",
    description="Платформа аналитики, AI-персонализации (152-ФЗ) и колл-центра",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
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
