from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

# ============================================================================
# AUTH & IDENTITY
# ============================================================================

class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    phone: str = Field(default="", max_length=40)
    password: str = Field(min_length=8, max_length=128)
    preferred_language: Literal["en", "sw"] = "en"


class LoginIn(BaseModel):
    email: EmailStr
    password: str
    mfa_code: str | None = None
    device_label: str = Field(default="Web Browser", max_length=120)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    mfa_required: bool = False
    user: dict[str, Any] | None = None


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=8)
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=8)


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class UserProfilePatch(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    preferred_language: Literal["en", "sw"] | None = None


# ============================================================================
# BUSINESS & TEAM
# ============================================================================

class BusinessIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    business_type: str = Field(default="Minimart / Duka", max_length=80)
    location: str = Field(default="Nairobi, Kenya", max_length=180)
    phone: str = Field(default="", max_length=40)
    email: str = Field(default="", max_length=255)
    country_code: str = Field(default="KE", min_length=2, max_length=2)
    currency: str = Field(default="KES", min_length=3, max_length=3)
    timezone: str = Field(default="Africa/Nairobi", max_length=64)


class BusinessPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    business_type: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=180)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=255)
    allow_negative_stock: bool | None = None
    awc_receivable_eligibility_pct: int | None = Field(default=None, ge=0, le=100)
    awc_payable_window_days: int | None = Field(default=None, ge=1, le=90)
    awc_protected_reserve_minor: int | None = Field(default=None, ge=0)
    awc_protected_reserve_pct: int | None = Field(default=None, ge=0, le=90)
    onboarding_completed: bool | None = None


class MemberInviteIn(BaseModel):
    email: EmailStr
    full_name: str = Field(default="", max_length=160)
    role: Literal["owner", "manager", "cashier", "accountant", "viewer"] = "cashier"
    temporary_password: str | None = Field(default=None, min_length=8, max_length=128)


class MemberRolePatch(BaseModel):
    role: Literal["owner", "manager", "cashier", "accountant", "viewer"]


class AccountingPeriodIn(BaseModel):
    name: str = Field(min_length=3, max_length=40)
    start_date: date
    end_date: date


# ============================================================================
# FINANCE, ACCOUNTS, LEDGER & TRANSACTIONS
# ============================================================================

