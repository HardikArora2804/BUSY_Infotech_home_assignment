from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import UserRole


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        trimmed = value.strip()
        if "@" not in trimmed or "." not in trimmed.split("@", 1)[-1]:
            raise ValueError("Invalid email address")
        return trimmed


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: UserRole

    model_config = ConfigDict(from_attributes=True)
