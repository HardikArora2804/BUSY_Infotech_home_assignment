import csv
import io
from dataclasses import dataclass

from pydantic import ValidationError

from app.errors import DomainError
from app.schemas.items import ItemCreate

MAX_IMPORT_BYTES = 1_048_576  # 1 MB
MAX_IMPORT_ROWS = 5_000
REQUIRED_COLUMNS = ("code", "title", "category")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_text(value: str) -> str:
    """Neutralize spreadsheet formula injection on text cells without altering numbers."""
    if value and value[0] in FORMULA_PREFIXES:
        return f"'{value}"
    return value


@dataclass(frozen=True)
class ParsedCsvRow:
    line: int
    code: str
    valid_item: ItemCreate | None
    errors: list[str]


def parse_items_csv(raw_bytes: bytes) -> list[ParsedCsvRow]:
    """Decode and validate an item-import CSV (line 1 = header, UTF-8/BOM)."""
    if len(raw_bytes) > MAX_IMPORT_BYTES:
        raise DomainError(
            "FILE_TOO_LARGE",
            "CSV file exceeds the 1 MB upload limit.",
            http_status=422,
        )

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DomainError(
            "INVALID_ENCODING",
            "Could not decode file as UTF-8. Please save as CSV UTF-8 and retry.",
            http_status=422,
        ) from exc

    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        raise DomainError("EMPTY_CSV", "CSV file is empty.", http_status=422)

    header = [col.strip().lower() for col in rows[0]]
    missing_cols = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing_cols:
        missing_str = ", ".join(missing_cols)
        raise DomainError(
            "INVALID_CSV_HEADER",
            f"CSV header is missing required column(s): {missing_str}.",
            http_status=422,
        )

    data_rows = rows[1:]
    if not data_rows:
        raise DomainError(
            "EMPTY_CSV",
            "CSV file contains only a header row and no items to import.",
            http_status=422,
        )
    if len(data_rows) > MAX_IMPORT_ROWS:
        raise DomainError(
            "TOO_MANY_ROWS",
            f"CSV file has {len(data_rows)} rows; maximum supported is {MAX_IMPORT_ROWS}.",
            http_status=422,
        )

    idx_code = header.index("code")
    idx_title = header.index("title")
    idx_category = header.index("category")

    seen_codes: dict[str, int] = {}
    parsed: list[ParsedCsvRow] = []

    for line_num, cells in enumerate(data_rows, start=2):
        raw_code = cells[idx_code] if idx_code < len(cells) else ""
        raw_title = cells[idx_title] if idx_title < len(cells) else ""
        raw_category = cells[idx_category] if idx_category < len(cells) else ""

        normalized_code = raw_code.strip().upper()

        try:
            item = ItemCreate(code=raw_code, title=raw_title, category=raw_category)
        except ValidationError as exc:
            errs = [err["msg"] for err in exc.errors()]
            parsed.append(
                ParsedCsvRow(
                    line=line_num,
                    code=normalized_code,
                    valid_item=None,
                    errors=errs,
                )
            )
            continue

        if item.code in seen_codes:
            first_line = seen_codes[item.code]
            parsed.append(
                ParsedCsvRow(
                    line=line_num,
                    code=item.code,
                    valid_item=None,
                    errors=[f"Duplicate code in file (already appears on line {first_line})."],
                )
            )
            continue

        seen_codes[item.code] = line_num
        parsed.append(ParsedCsvRow(line=line_num, code=item.code, valid_item=item, errors=[]))

    return parsed
