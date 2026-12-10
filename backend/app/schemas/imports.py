from pydantic import BaseModel


class ImportRowResultOut(BaseModel):
    line: int
    code: str
    ok: bool
    errors: list[str]


class ItemImportReportOut(BaseModel):
    total_rows: int
    imported_count: int
    error_count: int
    results: list[ImportRowResultOut]
