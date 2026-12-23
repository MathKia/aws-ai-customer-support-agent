import json
import os
import tempfile
from pathlib import Path


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
CONFIRMATIONS_FILE = DATA_DIR / "confirmations.json"


def load_confirmations() -> dict:
    """Load stored confirmation records."""
    if not CONFIRMATIONS_FILE.exists():
        return {}

    with CONFIRMATIONS_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_confirmations(confirmations: dict) -> None:
    """Atomically replace the confirmation registry file."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temporary_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=DATA_DIR,
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)

            json.dump(confirmations, temporary_file, indent=2)

            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, CONFIRMATIONS_FILE)

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
