import json
import os
import tempfile
from pathlib import Path

from dataclasses import asdict
from src.ticket_schema import SupportTicket


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TICKETS_FILE = DATA_DIR / "tickets.json"


def load_tickets() -> list[dict]:
    """Load stored tickets, returning an empty list if no file exists."""
    if not TICKETS_FILE.exists():
        return []

    with TICKETS_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_tickets(tickets: list[dict]) -> None:
    """Atomically replace the ticket file with updated records."""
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
            json.dump(tickets, temporary_file, indent=2)
            temporary_file.flush()
            os.fsync(temporary_file.fileno())

        os.replace(temporary_path, TICKETS_FILE)

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
