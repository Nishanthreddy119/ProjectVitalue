"""Request and response models. Validation happens here, at the API boundary."""
from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)
    # Both names are required. Validation lives here, at the API boundary, so the
    # rule holds no matter which client is calling.
    first_name: str = Field(min_length=1, max_length=60)
    last_name: str = Field(min_length=1, max_length=60)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    # The address is sent back with the code so the server can find this account's
    # active reset row and count failed guesses against it.
    email: EmailStr
    code: str = Field(min_length=4, max_length=12)
    new_password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: int
    email: EmailStr
    first_name: str
    last_name: str
    display_name: str | None
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class MessageResponse(BaseModel):
    message: str
    # Development convenience only, and only when no mail account is configured: the
    # code comes back in the response so the flow can be demonstrated without email.
    # Null as soon as SMTP is set up, and always null in production — which the
    # configuration guard enforces by refusing to start without SMTP there.
    dev_reset_code: str | None = None
