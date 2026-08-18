import secrets
import random
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import User, UserRole, OtpCode
from app.schemas.schemas import (
    RegisterRequest, LoginRequest, TokenResponse, UserOut,
    ForgotPasswordRequest, ForgotPasswordResponse, ResetPasswordRequest,
    SendOtpRequest, SendOtpResponse, VerifyOtpRequest,
)
from app.core.security import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account",
    description=(
        "Creates a new account as **Customer**, **Agent**, or **Distributor**. "
        "`company_name` and `gstin` are recommended when registering as Agent or Distributor. "
        "Agent/Distributor accounts are created with `is_verified = false` until reviewed."
    ),
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    if payload.role in (UserRole.ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(
            status_code=403,
            detail="Admin accounts cannot self-register. Ask a Super Admin to create one for you.",
        )

    existing = db.query(User).filter(User.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        role=payload.role,
        company_name=payload.company_name,
        gstin=payload.gstin,
        # Customers are auto-verified; Agent/Distributor need manual/admin verification.
        is_verified=(payload.role == UserRole.CUSTOMER),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post(
    "/login",
    response_model=TokenResponse,
    summary="Log in to a specific role portal",
    description=(
        "Logs a user in. The `role` field must match the role the account was "
        "registered with — the same email can only ever belong to one role."
    ),
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password.")

    if user.role != payload.role:
        raise HTTPException(
            status_code=403,
            detail=f"This email is registered as '{user.role.value}', not '{payload.role.value}'. "
                   f"Please choose the correct portal.",
        )

    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated.")

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get(
    "/me",
    response_model=UserOut,
    summary="Get the currently logged-in user's profile",
)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    summary="Request a password reset link",
    description=(
        "Generates a reset token valid for 30 minutes. "
        "**TODO (production):** this starter has no email provider wired up, so the "
        "token is returned directly in the response for local testing. Before shipping, "
        "send it via email (e.g. SendGrid/SES) and stop returning `dev_reset_token`."
    ),
)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email).first()
    # Always return the same message whether or not the account exists,
    # so this endpoint can't be used to enumerate registered emails.
    generic_message = "If an account with that email exists, a reset link has been sent."

    if not user:
        return ForgotPasswordResponse(message=generic_message)

    token = secrets.token_urlsafe(32)
    user.reset_token = token
    user.reset_token_expires = datetime.utcnow() + timedelta(minutes=30)
    db.commit()

    return ForgotPasswordResponse(message=generic_message, dev_reset_token=token)


@router.post(
    "/reset-password",
    summary="Reset password using a token from /forgot-password",
)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.reset_token == payload.token).first()
    if not user or not user.reset_token_expires or user.reset_token_expires < datetime.utcnow():
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")

    user.password_hash = hash_password(payload.new_password)
    user.reset_token = None
    user.reset_token_expires = None
    db.commit()

    return {"message": "Password updated. You can now log in with your new password."}


@router.post(
    "/send-otp",
    response_model=SendOtpResponse,
    summary="Send a login OTP to a registered phone number",
    description=(
        "Generates a 6-digit code valid for 5 minutes, for an account that already "
        "exists with this phone number and role. **TODO (production):** no SMS "
        "provider is wired up yet, so the code is returned directly in the response "
        "for local testing — send it via Twilio/MSG91/etc. instead and stop "
        "returning `dev_otp` before shipping."
    ),
)
def send_otp(payload: SendOtpRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.phone == payload.phone, User.role == payload.role).first()
    if not user:
        raise HTTPException(
            status_code=404,
            detail="No account found with this phone number for the selected account type. "
                   "Register first, or check you picked the right tab.",
        )
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been deactivated.")

    code = f"{random.randint(0, 999999):06d}"
    otp = OtpCode(
        phone=payload.phone,
        role=payload.role,
        code=code,
        expires_at=datetime.utcnow() + timedelta(minutes=5),
    )
    db.add(otp)
    db.commit()

    return SendOtpResponse(message="A 6-digit code has been sent to your phone.", dev_otp=code)


@router.post(
    "/verify-otp",
    response_model=TokenResponse,
    summary="Verify a login OTP and log in",
)
def verify_otp(payload: VerifyOtpRequest, db: Session = Depends(get_db)):
    otp = (
        db.query(OtpCode)
        .filter(
            OtpCode.phone == payload.phone,
            OtpCode.role == payload.role,
            OtpCode.code == payload.otp,
            OtpCode.is_used == False,  # noqa: E712
        )
        .order_by(OtpCode.created_at.desc())
        .first()
    )
    if not otp or otp.expires_at < datetime.utcnow():
        raise HTTPException(status_code=400, detail="This code is invalid or has expired.")

    user = db.query(User).filter(User.phone == payload.phone, User.role == payload.role).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=404, detail="Account not found or deactivated.")

    otp.is_used = True
    db.commit()

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))
