from datetime import date, datetime
from typing import List, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field

RoleType = Literal["admin", "operator", "director"]
OfferStatusType = Literal["Draft", "Approved", "Rejected"]
CallStatusType = Literal["Новый", "В работе", "Не дозвон", "Записан в МИС"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: RoleType
    is_active: bool
    is_verified: bool = True
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class UserCreateRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    role: RoleType


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=6, max_length=128)

    role: Literal["operator", "admin"] = "operator"
    admin_invite: Optional[str] = Field(default=None, max_length=128)


class RegisterResponse(BaseModel):
    message: str
    email: EmailStr
    requires_verification: bool = True


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class ResendCodeRequest(BaseModel):
    email: EmailStr


class RequestDeleteResponse(BaseModel):
    status: str
    email: EmailStr
    expires_in_seconds: int = 300


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    email: Optional[EmailStr] = None
    role: Optional[RoleType] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)
    is_active: Optional[bool] = None


class PatientCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    phone: Optional[str] = None
    gender: Optional[str] = None
    rfm_segment: str = "Новые"
    ltv_total: float = Field(default=0.0, ge=0)
    admin_notes: Optional[str] = None


class PatientUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    phone: Optional[str] = None
    gender: Optional[str] = None
    rfm_segment: Optional[str] = None
    ltv_total: Optional[float] = Field(default=None, ge=0)
    admin_notes: Optional[str] = None


class PatientFlagOut(BaseModel):
    flag_id: UUID
    source_visit_id: int
    do_not_disturb_until: Optional[date] = None
    needs_hygiene: bool
    unfinished_treatment: bool
    financial_balance: float
    inferred_context: Optional[str] = None
    extracted_at: datetime

    model_config = {"from_attributes": True}


class PatientSummaryOut(BaseModel):
    patient_id: str
    full_name: str
    phone: Optional[str] = None
    gender: Optional[str] = None
    rfm_segment: str
    ltv_total: float
    total_visits: int
    last_visit_date: Optional[date] = None
    do_not_disturb_until: Optional[date] = None
    is_dnd_active: bool
    needs_hygiene: bool
    unfinished_treatment: bool
    financial_balance: float
    latest_context: Optional[str] = None
    recommended_action: Optional[str] = None
    priority: Optional[str] = None
    ai_rationale: Optional[str] = None


class PatientPageOut(BaseModel):
    items: List[PatientSummaryOut]
    total: int


class VisitItemOut(BaseModel):
    service_name: str
    doctor_name: str
    qty: float
    price: float
    line_sum: float


class VisitOut(BaseModel):
    visit_id: int
    visit_date: date
    author: Optional[str] = None
    raw_comment: Optional[str] = None
    total_sum: float
    source_layer: str
    items: List[VisitItemOut] = []


class OfferOut(BaseModel):
    offer_id: UUID
    patient_id: str
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None
    rfm_segment: Optional[str] = None
    ltv_total: Optional[float] = None
    source_visit_id: Optional[int] = None
    llm_provider: str
    anonymized_prompt: str
    offer_text: str
    call_script: str
    channel: str
    recommended_action: str = "call"
    priority: str = "medium"
    ai_rationale: Optional[str] = None
    status: str
    trigger_reason: Optional[str] = None
    estimated_revenue: float
    created_at: datetime
    approved_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CallTaskOut(BaseModel):
    task_id: UUID
    patient_id: str
    patient_name: Optional[str] = None
    patient_phone: Optional[str] = None
    rfm_segment: Optional[str] = None
    ltv_total: Optional[float] = None
    offer_id: Optional[UUID] = None
    reason: str
    financial_balance: float
    recommended_action: str = "call"
    priority: str = "medium"
    ai_rationale: Optional[str] = None
    message_text: Optional[str] = None
    call_script: str
    status: str
    notes: Optional[str] = None
    expected_revenue: float
    created_at: datetime
    updated_at: datetime


class PatientDetailOut(BaseModel):
    profile: PatientSummaryOut
    admin_notes: Optional[str] = None
    flags: List[PatientFlagOut]
    visits: List[VisitOut]
    offers: List[OfferOut]
    call_tasks: List[CallTaskOut]


class OfferUpdateRequest(BaseModel):
    offer_text: Optional[str] = None
    call_script: Optional[str] = None
    channel: Optional[str] = None
    recommended_action: Optional[Literal["call", "message"]] = None


class BulkApproveRequest(BaseModel):
    recommended_action: Optional[str] = None
    priority: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=2000)


class BulkApproveResponse(BaseModel):
    approved_count: int
    tasks_created: int


class OffersSummaryOut(BaseModel):
    total: int
    draft: int
    approved: int
    rejected: int
    call_recommended: int
    message_recommended: int
    high_priority: int
    potential_revenue: float


class CallCenterSummaryOut(BaseModel):
    total: int
    to_call: int
    to_message: int
    high_priority: int
    in_work: int
    booked: int
    booked_revenue: float


class CallTaskUpdateRequest(BaseModel):
    status: Optional[CallStatusType] = None
    notes: Optional[str] = None
    expected_revenue: Optional[float] = None


class GenerateSegmentOffersRequest(BaseModel):
    rfm_segment: str = "ALL"
    limit: int = Field(default=15, ge=1, le=100)


class GenerateSegmentOffersResponse(BaseModel):
    generated_count: int
    skipped_dnd: int
    skipped_existing: int


class IngestLogOut(BaseModel):
    ingest_id: UUID
    filename: str
    sha256: str
    rows_processed: int
    status: str
    pipeline_steps: List[str]
    uploaded_by_email: Optional[str] = None
    created_at: datetime


class IngestResponse(BaseModel):
    status: str
    duplicate: bool = False
    filename: str
    sha256: str
    rows_processed: int
    steps: List[str]
    created_offers: int
    dnd_blocked: int
    affected_patients: List[str]
    files_total: int = 1
    files_processed: int = 1
    files_duplicate: int = 0
    files_failed: int = 0


class IngestJobOut(BaseModel):
    job_id: UUID
    filename: str
    status: str
    files_total: int
    files_unpacked: int
    files_parsed: int
    files_duplicate: int
    files_failed: int
    visits_saved: int
    ai_total: int
    ai_completed: int
    created_offers: int
    dnd_blocked: int
    steps: List[str]
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class LlmStatusOut(BaseModel):
    active_provider: str
    label: str
    model: str
    ollama_reachable: bool
    ollama_error: Optional[str] = None
    fallback_configured: bool
    fallback_provider: str
    fallback_model: str


class BatchRecalculateResponse(BaseModel):
    status: str
    patients_updated: int
    visits_merged: int
    message: str


class AnalyticsOverviewOut(BaseModel):
    total_revenue: float
    avg_ltv: float
    avg_check: float = 0.0
    churn_risk_count: int
    one_time_churned_count: int = 0
    unfinished_count: int = 0
    implant_patients_count: int = 0
    hygiene_only_count: int = 0
    empty_visits: int = 0
    empty_visits_rate: float = 0.0
    potential_recovery_revenue: float = 0.0
    call_conversion_rate: float
    recovered_revenue: float
    total_patients: int
    total_visits: int
    monthly_revenue: List[dict]
    rfm_distribution: List[dict]
    top_services: List[dict] = []
    top_categories: List[dict] = []
    top_doctors: List[dict] = []
    return_funnel: List[dict]
