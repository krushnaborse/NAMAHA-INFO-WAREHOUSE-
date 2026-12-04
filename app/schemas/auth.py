"""Schemas for authentication and seller settings."""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, max_length=160, description="Username or email")
    password: str = Field(..., min_length=1, max_length=200)


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    store_name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class UpdateProfileRequest(BaseModel):
    store_name: str = Field(..., min_length=2, max_length=160)
    email: EmailStr


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=200)
    new_password: str = Field(..., min_length=8, max_length=200)
