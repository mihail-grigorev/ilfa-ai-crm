import uuid
from datetime import datetime, date
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.postgres import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False)  # admin | operator | director
    is_active = Column(Boolean, nullable=False, default=True)
    is_verified = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PendingRegistration(Base):
    __tablename__ = "pending_registrations"

    email = Column(String(255), primary_key=True)
    full_name = Column(String(255), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False)
    code_hash = Column(String(128), nullable=False)
    code_sent_at = Column(DateTime, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    attempts = Column(Integer, nullable=False, default=0)

class VerificationCode(Base):
    __tablename__ = "verification_codes"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email = Column(String(255), nullable=False, index=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    purpose = Column(String(32), nullable=False)  # register | delete_patient
    target_id = Column(String(64), nullable=True)  # e.g. patient_id for delete_patient
    code_hash = Column(String(128), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    used = Column(Boolean, nullable=False, default=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class PatientProfile(Base):
    __tablename__ = "patients_profile"

    patient_id = Column(String(64), primary_key=True)
    last_name = Column(String(128), nullable=False)
    first_name = Column(String(128), nullable=False)
    middle_name = Column(String(128), nullable=True)
    phone = Column(String(32), nullable=True)
    gender = Column(String(16), nullable=True)
    rfm_segment = Column(String(64), nullable=False, default="Новые")
    ltv_total = Column(Numeric(12, 2), nullable=False, default=0)
    total_visits = Column(Integer, nullable=False, default=0)
    last_visit_date = Column(Date, nullable=True)
    admin_notes = Column(Text, nullable=True)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    flags = relationship("PatientFlag", back_populates="patient", cascade="all, delete-orphan")
    offers = relationship("AiOffer", back_populates="patient", cascade="all, delete-orphan")
    call_tasks = relationship("CallTask", back_populates="patient", cascade="all, delete-orphan")


class PatientFlag(Base):
    __tablename__ = "patient_flags"

    flag_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(String(64), ForeignKey("patients_profile.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    source_visit_id = Column(BigInteger, nullable=False)
    do_not_disturb_until = Column(Date, nullable=True)
    needs_hygiene = Column(Boolean, nullable=False, default=False)
    unfinished_treatment = Column(Boolean, nullable=False, default=False)
    financial_balance = Column(Numeric(10, 2), nullable=False, default=0)
    inferred_context = Column(String(500), nullable=True)
    extracted_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    patient = relationship("PatientProfile", back_populates="flags")


class AiOffer(Base):
    __tablename__ = "ai_offers"

    offer_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(String(64), ForeignKey("patients_profile.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    source_visit_id = Column(BigInteger, nullable=True)
    llm_provider = Column(String(32), nullable=False, default="fallback-rules")
    anonymized_prompt = Column(Text, nullable=False)
    offer_text = Column(Text, nullable=False)
    call_script = Column(Text, nullable=False)
    channel = Column(String(32), nullable=False, default="call_center")
    recommended_action = Column(String(32), nullable=False, default="call")  # call | message
    priority = Column(String(16), nullable=False, default="medium")  # high | medium | normal
    ai_rationale = Column(Text, nullable=True)
    status = Column(String(32), nullable=False, default="Draft")  # Draft | Approved | Rejected
    trigger_reason = Column(String(255), nullable=True)
    estimated_revenue = Column(Numeric(12, 2), nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)

    patient = relationship("PatientProfile", back_populates="offers")


class CallTask(Base):
    __tablename__ = "call_tasks"

    task_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id = Column(String(64), ForeignKey("patients_profile.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    offer_id = Column(UUID(as_uuid=True), ForeignKey("ai_offers.offer_id", ondelete="SET NULL"), nullable=True)
    assigned_operator_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reason = Column(String(255), nullable=False)
    financial_balance = Column(Numeric(10, 2), nullable=False, default=0)
    recommended_action = Column(String(32), nullable=False, default="call")  # call | message
    priority = Column(String(16), nullable=False, default="medium")  # high | medium | normal
    ai_rationale = Column(Text, nullable=True)
    message_text = Column(Text, nullable=True)
    call_script = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="Новый")  # Новый | В работе | Не дозвон | Записан в МИС
    notes = Column(Text, nullable=True)
    expected_revenue = Column(Numeric(12, 2), nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    patient = relationship("PatientProfile", back_populates="call_tasks")


class ExportLog(Base):
    __tablename__ = "export_logs"

    export_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_type = Column(String(64), nullable=False)
    created_by_role = Column(String(64), nullable=False)
    created_by_email = Column(String(255), nullable=True)
    rows_count = Column(Integer, nullable=False, default=0)
    file_name = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class IngestLog(Base):
    __tablename__ = "ingest_logs"

    ingest_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), nullable=False)
    sha256 = Column(String(64), unique=True, nullable=False)
    rows_processed = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="Processed")
    pipeline_steps = Column(Text, nullable=False)
    uploaded_by_email = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class IngestJob(Base):
    __tablename__ = "ingest_jobs"

    job_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename = Column(String(255), nullable=False)
    status = Column(String(32), nullable=False, default="queued")
    files_total = Column(Integer, nullable=False, default=0)
    files_unpacked = Column(Integer, nullable=False, default=0)
    files_parsed = Column(Integer, nullable=False, default=0)
    files_duplicate = Column(Integer, nullable=False, default=0)
    files_failed = Column(Integer, nullable=False, default=0)
    visits_saved = Column(Integer, nullable=False, default=0)
    ai_total = Column(Integer, nullable=False, default=0)
    ai_completed = Column(Integer, nullable=False, default=0)
    created_offers = Column(Integer, nullable=False, default=0)
    dnd_blocked = Column(Integer, nullable=False, default=0)
    steps = Column(Text, nullable=False, default="[]")
    error_message = Column(Text, nullable=True)
    uploaded_by_email = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)

class VisitPublication(Base):
    __tablename__ = "visit_publications"

    job_id = Column(UUID(as_uuid=True), ForeignKey("ingest_jobs.job_id"), primary_key=True)
    published_at = Column(DateTime)

class OfferPublication(Base):
    __tablename__ = "offer_publications"

    event_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    offer_id = Column(UUID(as_uuid=True), ForeignKey("ai_offers.offer_id", ondelete="CASCADE"), nullable=False)
    approved_at = Column(DateTime, nullable=False)
    published_at = Column(DateTime)

class FinanceShadowResult(Base):
    """Non-authoritative classifier output; never used in CRM balances or UI."""
    __tablename__ = "finance_shadow_results"
    __table_args__ = (UniqueConstraint("source_visit_id", "patient_id", "input_sha256", name="uq_finance_shadow_input"),)
    result_id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_visit_id = Column(BigInteger, nullable=False, index=True)
    patient_id = Column(String(64), ForeignKey("patients_profile.patient_id", ondelete="CASCADE"), nullable=False, index=True)
    input_sha256 = Column(String(64), nullable=False)
    classifier_version = Column(String(32), nullable=False)
    outcome = Column(String(16), nullable=False)
    event_count = Column(Integer, nullable=False, default=0)
    events_json = Column(Text, nullable=True)
    error_code = Column(String(64), nullable=True)
    processed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
