import csv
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


def _format_row_errors(exc: ValidationError) -> list[str]:
    messages: list[str] = []
    for err in exc.errors():
        loc = err.get("loc") or ()
        field = str(loc[0]) if loc else "row"
        raw_msg = err.get("msg", "Invalid value")
        if raw_msg.startswith("Value error, "):
            raw_msg = raw_msg[len("Value error, ") :]
        messages.append(f"{field}: {raw_msg}")
    return messages


def _parse_csv_line(raw_line: str) -> list[str]:
    if raw_line.count('"') % 2 == 1:
        raise csv.Error("unclosed quote")
    parsed = next(csv.reader([raw_line]))
    return parsed


def parse_items_csv(raw_bytes: bytes) -> list[ParsedCsvRow]:
    """Decode and validate an item-import CSV line by line (line 1 = header, UTF-8/BOM)."""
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

    raw_lines = text.splitlines()
    if not raw_lines:
        raise DomainError("EMPTY_CSV", "CSV file is empty.", http_status=422)

    try:
        header = [col.strip().lower() for col in _parse_csv_line(raw_lines[0])]
    except csv.Error as exc:
        raise DomainError(
            "INVALID_CSV_HEADER",
            f"CSV header is malformed: {exc}.",
            http_status=422,
        ) from exc

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in header]
    if missing_cols:
        missing_str = ", ".join(missing_cols)
        raise DomainError(
            "INVALID_CSV_HEADER",
            f"CSV header is missing required column(s): {missing_str}.",
            http_status=422,
        )

    data_lines = raw_lines[1:]
    if not data_lines:
        raise DomainError(
            "EMPTY_CSV",
            "CSV file contains only a header row and no items to import.",
            http_status=422,
        )
    if len(data_lines) > MAX_IMPORT_ROWS:
        raise DomainError(
            "TOO_MANY_ROWS",
            f"CSV file has {len(data_lines)} rows; maximum supported is {MAX_IMPORT_ROWS}.",
            http_status=422,
        )

    idx_code = header.index("code")
    idx_title = header.index("title")
    idx_category = header.index("category")

    seen_codes: dict[str, int] = {}
    parsed: list[ParsedCsvRow] = []

    for line_num, raw_line in enumerate(data_lines, start=2):
        try:
            cells = _parse_csv_line(raw_line)
        except csv.Error as exc:
            first_cell = raw_line.split(",", 1)[0].strip().strip('"').upper()
            parsed.append(
                ParsedCsvRow(
                    line=line_num,
                    code=first_cell[:64],
                    valid_item=None,
                    errors=[f"Malformed CSV row ({exc})."],
                )
            )
            continue

        raw_code = cells[idx_code] if idx_code < len(cells) else ""
        raw_title = cells[idx_title] if idx_title < len(cells) else ""
        raw_category = cells[idx_category] if idx_category < len(cells) else ""

        normalized_code = raw_code.strip().upper()

        try:
            item = ItemCreate(code=raw_code, title=raw_title, category=raw_category)
        except ValidationError as exc:
            parsed.append(
                ParsedCsvRow(
                    line=line_num,
                    code=normalized_code,
                    valid_item=None,
                    errors=_format_row_errors(exc),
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
