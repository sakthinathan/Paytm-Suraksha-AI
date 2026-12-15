import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MerchantCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=10, max_length=16, pattern=r"^\+?\d{10,15}$")
    business_name: str = Field(min_length=1, max_length=160)
    preferred_language: str = Field(default="en", min_length=2, max_length=10, pattern=r"^[A-Za-z-]+$")

    @field_validator("display_name", "business_name")
    @classmethod
    def strip_nonempty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class MerchantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    phone: str
    business_name: str
    preferred_language: str
    status: str
    created_at: datetime
