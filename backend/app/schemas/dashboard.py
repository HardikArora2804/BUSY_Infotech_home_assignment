from datetime import date

from pydantic import BaseModel

from app.domain.loan_rules import EffectiveLoanStatus


class StatusCountOut(BaseModel):
    status: EffectiveLoanStatus
    count: int


class CustodianBreakdownRowOut(BaseModel):
    librarian_id: int | None
    librarian_name: str
    requested: int
    issued: int
    overdue: int
    returned: int
    lost: int
    cancelled: int
    total: int


class WeeklyReturnPointOut(BaseModel):
    week_start: date
    returned_count: int


class DashboardOut(BaseModel):
    items_out: int
    items_overdue: int
    returned_this_week: int
    total_items: int
    archived_items: int
    status_breakdown: list[StatusCountOut]
    custodian_breakdown: list[CustodianBreakdownRowOut] | None = None
    returns_by_week: list[WeeklyReturnPointOut] | None = None
