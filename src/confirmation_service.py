#imports
import secrets
import time
from dataclasses import dataclass, asdict
from typing import Any
from src.confirmation_repository import load_confirmations, save_confirmations, CONFIRMATIONS_FILE
from filelock import FileLock

#constants
CONFIRMATION_TTL_SECONDS = 300
CONFIRMATION_LOCK = FileLock(str(CONFIRMATIONS_FILE) + ".lock")

# set of unique allowed write operations needing confirmation
ALLOWED_ACTIONS = {
    "create_ticket",
    "escalate_ticket",
}


@dataclass
class Confirmation:
    action: str
    arguments: dict[str, Any]
    expires_at: float
    used: bool = False


# generate bearer token to store Confirmation object in confirmations.json
def issue_confirmation(
    action: str,
    arguments: dict[str, Any],
) -> str:
    """Issue a token for an explicitly approved application action."""

    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"Unsupported action: {action}")

    token = secrets.token_urlsafe(32)

    confirmation = Confirmation(
        action=action,
        arguments=arguments.copy(),
        expires_at=time.time() + CONFIRMATION_TTL_SECONDS,
    )

    with CONFIRMATION_LOCK:
        confirmations = load_confirmations()
        confirmations[token] = asdict(confirmation)
        save_confirmations(confirmations)

    return token

# verifies token is valid, not used/expired/mismatched, before being used
def consume_confirmation(
    token: str,
    action: str,
    arguments: dict[str, Any],
) -> None:
    """Validate and consume a persisted confirmation token."""
    with CONFIRMATION_LOCK:
        confirmations = load_confirmations()
        confirmation = confirmations.get(token)

        if confirmation is None:
            raise ValueError("Invalid confirmation token.")

        if confirmation["used"]:
            raise ValueError("Confirmation token already used.")

        if time.time() >= confirmation["expires_at"]:
            raise ValueError("Confirmation token expired.")

        if confirmation["action"] != action:
            raise ValueError("Confirmation action mismatch.")

        if confirmation["arguments"] != arguments:
            raise ValueError("Confirmation arguments mismatch.")

        confirmation["used"] = True
        save_confirmations(confirmations)
