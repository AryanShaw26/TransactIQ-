from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import Role, StrictRequest


class CompanyBrief(BaseModel):
    company_id: str
    name: str


class UserOut(BaseModel):
    user_id: UUID
    name: str
    email: EmailStr
    role: Role
    email_verified: bool
    department_id: UUID | None = None
    company: CompanyBrief | None = None


class RegisterRequest(StrictRequest):
    name: str = Field(min_length=2, max_length=80)
    email: EmailStr = Field(max_length=254)
    company_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(StrictRequest):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class RefreshResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UpdateMeRequest(StrictRequest):
    name: str = Field(min_length=2, max_length=80)


class VerifyEmailRequest(StrictRequest):
    token: str = Field(min_length=10, max_length=256)


class ForgotPasswordRequest(StrictRequest):
    email: EmailStr = Field(max_length=254)


class AcceptedResponse(BaseModel):
    status: str = "accepted"


class ResetPasswordRequest(StrictRequest):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)


class ChangePasswordRequest(StrictRequest):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
