from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

engine = create_engine(settings.postgres_url, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def lock_visit_writes(db):
    """Serialize batch snapshots, ingestion writes and patient removal."""
    db.execute(text("SELECT pg_advisory_xact_lock(43802001)"))
