from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.loans import LoanBorrowerOut, LoanItemRefOut


class OverdueAlertOut(BaseModel):
    loan_id: int
    item: LoanItemRefOut
    borrower: LoanBorrowerOut
    issued_at: datetime
    due_date: date
    days_overdue: int


class AlertListOut(BaseModel):
    alerts: list[OverdueAlertOut]
    count: int


class AlertCountOut(BaseModel):
    count: int


class DismissAlertOut(BaseModel):
    loan_id: int
    dismissed: bool
