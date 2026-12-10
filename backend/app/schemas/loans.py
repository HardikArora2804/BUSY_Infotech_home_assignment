from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domain.loan_rules import (
    EffectiveLoanStatus,
    LoanAction,
    LoanEventType,
    LoanStatus,
)


class LoanSortField(StrEnum):
    REQUESTED_AT = "requested_at"
    DUE_DATE = "due_date"
    STATUS = "status"


class SortDir(StrEnum):
    ASC = "asc"
    DESC = "desc"


def _clean_optional_note(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class CreateLoanRequest(BaseModel):
    item_id: int
    borrower_id: int | None = None
    due_date: date | None = None
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_note(value)


class IssueLoanRequest(BaseModel):
    due_date: date
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_note(value)


class LoanActionNoteRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_note(value)


class AddNoteRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)

    @field_validator("text")
    @classmethod
    def _clean_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Note text cannot be empty")
        return stripped


class LoanBorrowerOut(BaseModel):
    id: int
    name: str
    email: str

    model_config = ConfigDict(from_attributes=True)


class LoanItemRefOut(BaseModel):
    id: int
    code: str
    title: str
    category: str
    missing_since: datetime | None
    archived_at: datetime | None

    model_config = ConfigDict(from_attributes=True)


class LoanEventOut(BaseModel):
    id: int
    type: LoanEventType
    actor_id: int
    actor_name: str
    note: str | None
    occurred_at: datetime


class LoanRowOut(BaseModel):
    id: int
    item: LoanItemRefOut
    borrower: LoanBorrowerOut
    status: LoanStatus
    effective_status: EffectiveLoanStatus
    requested_at: datetime
    issued_at: datetime | None
    due_date: date | None
    closed_at: datetime | None


class LoanDetailOut(LoanRowOut):
    events: list[LoanEventOut]
    allowed_actions: list[LoanAction]


class LoanListOut(BaseModel):
    rows: list[LoanRowOut]
    total: int
    page: int
    page_size: int


class BulkReturnRequest(BaseModel):
    loan_ids: list[int] = Field(min_length=1)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def _clean_note(cls, value: str | None) -> str | None:
        return _clean_optional_note(value)


class BulkReturnItemOut(BaseModel):
    loan_id: int
    ok: bool
    message: str


class BulkReturnReportOut(BaseModel):
    total: int
    succeeded_count: int
    failed_count: int
    results: list[BulkReturnItemOut]
