from datetime import datetime, timedelta
from hmac import compare_digest
import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db.postgres import get_db
from app.models import User, VerificationCode
from app.schemas import (
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    RegisterResponse,
    ResendCodeRequest,
    TokenResponse,
    UserOut,
    VerifyEmailRequest,
)
from app.services.auth import (
    create_access_token,
    generate_6digit_code,
    get_current_user,
    hash_password,
    hash_verification_code,
    verify_code_hash,
    verify_password,
)
from app.services.smtp_service import send_registration_code_email

router = APIRouter(prefix="/auth", tags=["Auth"])
logger = logging.getLogger(__name__)

REGISTER_CODE_TTL_MINUTES = 10
RESEND_COOLDOWN_SECONDS = 60
MAX_CODE_ATTEMPTS = 5


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Неверный email или пароль",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Аккаунт деактивирован администратором",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email не подтверждён. Введите 6-значный код из письма.",
        )
    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


async def _issue_registration_code(db: Session, user: User) -> None:
    code = generate_6digit_code()
    now = datetime.utcnow()
    db.add(VerificationCode(
        email=user.email,
        user_id=user.id,
        purpose="register",
        code_hash=hash_verification_code(code, "register", user.email),
        expires_at=now + timedelta(minutes=REGISTER_CODE_TTL_MINUTES),
        created_at=now,
    ))
    db.flush()
    try:
        await send_registration_code_email(user.email, user.full_name, code)
    except Exception as exc:
        db.rollback()
        logger.warning("Registration email delivery failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=502,
            detail="Почтовый сервер не принял письмо. Попробуйте ещё раз позже.",
        ) from exc
    db.commit()


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.lower().strip()
    if payload.role == "admin":
        expected = settings.REGISTRATION_ADMIN_INVITE.encode("utf-8")
        supplied = (payload.admin_invite or "").encode("utf-8")
        if not expected or not compare_digest(supplied, expected):
            raise HTTPException(status_code=403, detail="Для регистрации администратора нужен действующий код приглашения")

    existing = db.query(User).filter(User.email == email_norm).first()
    if existing:
        if existing.is_active and not existing.is_verified:
            raise HTTPException(status_code=409, detail="Аккаунт уже создан. Откройте подтверждение email и запросите код.")
        raise HTTPException(status_code=409, detail="Пользователь с таким email уже существует")

    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
        is_verified=False,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Пользователь с таким email уже существует") from exc
    await _issue_registration_code(db, user)
    return RegisterResponse(message="Код подтверждения отправлен на ваш email", email=email_norm)

@router.post("/verify-email", response_model=TokenResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).with_for_update().first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Аккаунт деактивирован администратором")
    if user.is_verified:
        raise HTTPException(status_code=409, detail="Email уже подтверждён. Войдите с паролем.")

    now = datetime.utcnow()
    vcode = (
        db.query(VerificationCode)
        .filter(
            VerificationCode.email == email_norm,
            VerificationCode.purpose == "register",
            VerificationCode.used.is_(False),
        )
        .order_by(VerificationCode.created_at.desc())
        .first()
    )
    if not vcode:
        raise HTTPException(status_code=400, detail="Код подтверждения не найден. Запросите новый код.")
    if vcode.expires_at < now:
        raise HTTPException(status_code=400, detail="Срок действия кода истёк. Запросите новый код.")
    if vcode.attempts >= MAX_CODE_ATTEMPTS:
        raise HTTPException(status_code=429, detail="Превышено число попыток. Запросите новый код.")

    if not verify_code_hash(payload.code, "register", email_norm, vcode.code_hash):
        vcode.attempts += 1
        db.commit()
        raise HTTPException(status_code=400, detail="Неверный код подтверждения")

    vcode.used = True
    user.is_verified = True
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/resend-code", response_model=RegisterResponse)
async def resend_verification_code(payload: ResendCodeRequest, db: Session = Depends(get_db)):
    email_norm = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email_norm).with_for_update().first()
    if not user:
        raise HTTPException(status_code=404, detail="Пользователь не найден")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Аккаунт деактивирован администратором")
    if user.is_verified:
        raise HTTPException(status_code=400, detail="Email уже подтверждён")

    now = datetime.utcnow()
    latest = (
        db.query(VerificationCode)
        .filter(
            VerificationCode.email == email_norm,
            VerificationCode.purpose == "register",
        )
        .order_by(VerificationCode.created_at.desc())
        .first()
    )
    if latest and (now - latest.created_at).total_seconds() < RESEND_COOLDOWN_SECONDS:
        wait_sec = int(RESEND_COOLDOWN_SECONDS - (now - latest.created_at).total_seconds()) + 1
        raise HTTPException(
            status_code=429,
            detail=f"Повторная отправка возможна через {wait_sec} сек.",
        )

    db.query(VerificationCode).filter(
        VerificationCode.email == email_norm,
        VerificationCode.purpose == "register",
        VerificationCode.used.is_(False),
    ).update({"used": True})

    await _issue_registration_code(db, user)
    return RegisterResponse(
        message="Новый код подтверждения отправлен на email",
        email=email_norm,
        requires_verification=True,
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if payload.email is not None:
        email_norm = payload.email.lower().strip()
        existing = db.query(User).filter(User.email == email_norm, User.id != current_user.id).first()
        if existing:
            raise HTTPException(status_code=400, detail="Этот email уже занят")
        current_user.email = email_norm
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.password is not None:
        current_user.password_hash = hash_password(payload.password)

    db.commit()
    db.refresh(current_user)
    return UserOut.model_validate(current_user)


@router.delete("/me")
def delete_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    db.delete(current_user)
    db.commit()
    return {"status": "deleted"}
