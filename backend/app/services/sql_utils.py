def escape_like(value: str) -> str:
    """Escape SQL LIKE/ILIKE wildcards so user text matches literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
