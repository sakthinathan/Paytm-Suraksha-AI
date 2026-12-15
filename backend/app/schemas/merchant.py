import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class MerchantCreate(BaseModel):
    owner_name: str = Field(min_length=1, max_length=120)
    business_name: str = Field(min_length=1, max_length=160)
    business_type: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=10, max_length=16, pattern=r"^\+?\d{10,15}$")
    email: EmailStr | None = None
    preferred_language: str = Field(
        default="en", min_length=2, max_length=10, pattern=r"^[A-Za-z-]+$"
    )
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)

    @field_validator("owner_name", "business_name", "business_type", "city", "state")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class MerchantUpdate(BaseModel):
    owner_name: str | None = Field(default=None, min_length=1, max_length=120)
    business_name: str | None = Field(default=None, min_length=1, max_length=160)
    business_type: str | None = Field(default=None, min_length=1, max_length=80)
    phone: str | None = Field(default=None, min_length=10, max_length=16, pattern=r"^\+?\d{10,15}$")
    email: EmailStr | None = None
    preferred_language: str | None = Field(
        default=None, min_length=2, max_length=10, pattern=r"^[A-Za-z-]+$"
    )
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)

    @field_validator("owner_name", "business_name", "business_type", "city", "state")
    @classmethod
    def strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class MerchantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    auth_user_id: uuid.UUID | None
    owner_name: str
    business_name: str
    business_type: str
    phone: str
    email: str | None
    preferred_language: str
    city: str | None
    state: str | None
    status: str
    created_at: datetime
    updated_at: datetime
