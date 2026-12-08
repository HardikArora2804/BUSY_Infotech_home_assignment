import importlib.util
import json
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _ensure_backend_venv() -> None:
    if importlib.util.find_spec("fastapi") is not None:
        return
    for candidate in (
        BACKEND_DIR / ".venv" / "Scripts" / "python.exe",
        BACKEND_DIR / ".venv" / "bin" / "python",
    ):
        if candidate.exists():
            result = subprocess.run([str(candidate), str(Path(__file__).resolve())])
            sys.exit(result.returncode)
    raise RuntimeError("fastapi is not installed in the active Python environment.")


def main() -> None:
    _ensure_backend_venv()
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    from app.main import app  # noqa: PLC0415

    output_path = BACKEND_DIR / "openapi.json"
    schema_text = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    with output_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(schema_text)


if __name__ == "__main__":
    main()
