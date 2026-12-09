from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.loan_rules import EffectiveLoanStatus, LoanStatus
from app.models import AvailabilityStatus


def _normalize_code(value: str) -> str:
    cleaned = value.strip().upper()
    if not cleaned:
        raise ValueError("Item code cannot be empty")
    return cleaned


def _normalize_text(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} cannot be empty")
    return cleaned


class CustodianOut(BaseModel):
    id: int
    name: str
    email: str

    model_config = ConfigDict(from_attributes=True)


class ItemCreate(BaseModel):
    code: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    category: str = Field(min_length=1, max_length=80)

    @field_validator("code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return _normalize_code(value)

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str) -> str:
        return _normalize_text(value, "Title")

    @field_validator("category")
    @classmethod
    def _clean_category(cls, value: str) -> str:
        return _normalize_text(value, "Category")


class ItemUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=64)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=80)

    @field_validator("code")
    @classmethod
    def _clean_code(cls, value: str | None) -> str | None:
        return _normalize_code(value) if value is not None else None

    @field_validator("title")
    @classmethod
    def _clean_title(cls, value: str | None) -> str | None:
        return _normalize_text(value, "Title") if value is not None else None

    @field_validator("category")
    @classmethod
    def _clean_category(cls, value: str | None) -> str | None:
        return _normalize_text(value, "Category") if value is not None else None


class SetCustodiansRequest(BaseModel):
    librarian_ids: list[int]


class ItemSummaryOut(BaseModel):
    id: int
    code: str
    title: str
    category: str
    availability: AvailabilityStatus
    archived_at: datetime | None
    missing_since: datetime | None
    created_at: datetime
    updated_at: datetime
    custodians: list[CustodianOut]


class ItemLoanOut(BaseModel):
    id: int
    borrower: CustodianOut
    status: LoanStatus
    effective_status: EffectiveLoanStatus
    requested_at: datetime
    issued_at: datetime | None
    due_date: date | None
    closed_at: datetime | None


class ItemDetailOut(ItemSummaryOut):
    loans: list[ItemLoanOut]


class ItemListOut(BaseModel):
    rows: list[ItemSummaryOut]
    total: int
    page: int
    page_size: int
