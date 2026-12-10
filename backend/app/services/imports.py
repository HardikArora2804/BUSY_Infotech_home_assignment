from datetime import datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.domain.csv_rows import parse_items_csv
from app.errors import DomainError
from app.models import Item, User, UserRole
from app.schemas.imports import ImportRowResultOut, ItemImportReportOut


def import_items_csv(
    db: Session,
    actor: User,
    now: datetime,
    *,
    raw_bytes: bytes,
) -> ItemImportReportOut:
    if actor.role != UserRole.LIBRARIAN:
        raise DomainError("FORBIDDEN", "Only librarians can import items.", http_status=403)

    parsed_rows = parse_items_csv(raw_bytes)
    results: list[ImportRowResultOut] = []
    imported_count = 0

    for row in parsed_rows:
        if row.valid_item is None:
            results.append(
                ImportRowResultOut(
                    line=row.line,
                    code=row.code,
                    ok=False,
                    errors=row.errors,
                )
            )
            continue

        stmt = (
            insert(Item)
            .values(
                code=row.valid_item.code,
                title=row.valid_item.title,
                category=row.valid_item.category,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(index_elements=[Item.code])
            .returning(Item.id)
        )
        inserted_id = db.scalar(stmt)
        if inserted_id is None:
            results.append(
                ImportRowResultOut(
                    line=row.line,
                    code=row.valid_item.code,
                    ok=False,
                    errors=[f"Item code '{row.valid_item.code}' already exists in catalogue."],
                )
            )
            continue

        imported_count += 1
        results.append(
            ImportRowResultOut(
                line=row.line,
                code=row.valid_item.code,
                ok=True,
                errors=[],
            )
        )

    db.flush()
    return ItemImportReportOut(
        total_rows=len(results),
        imported_count=imported_count,
        error_count=len(results) - imported_count,
        results=results,
    )
