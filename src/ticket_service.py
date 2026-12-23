import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.ticket_repository import load_tickets, save_tickets
from src.ticket_rules import get_assigned_team
from src.ticket_schema import SupportTicket
from src.confirmation_service import consume_confirmation


CUSTOMERS_FILE = (
    Path(__file__).resolve().parent.parent / "data" / "customers.json"
)


def load_customers() -> list[dict]:
    """Load the synthetic customer records."""
    with CUSTOMERS_FILE.open("r", encoding="utf-8") as file:
        return json.load(file)


def create_ticket(
    customer_ref: str,
    category: str,
    summary: str,
    request_id: str,
    confirmation_token: str,
) -> dict:
    """Validate, create and persist a customer-support ticket."""

    # 1. Validate customer.
    valid_customers = {
        customer["customer_ref"] for customer in load_customers()
    }

    if customer_ref not in valid_customers:
        raise ValueError(f"Unknown customer: {customer_ref}")

    # 2. Validate category and derive the assigned team.
    assigned_team = get_assigned_team(category)

    # 3. Validate required text fields.
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("Ticket summary must be a non-empty string.")

    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("Request ID must be a non-empty string.")
    
    # 4. validate create_ticket request with confirmation 
    consume_confirmation(
        token=confirmation_token,
        action="create_ticket",
        arguments={
            "customer_ref": customer_ref,
            "category": category,
            "summary": summary,
            "request_id": request_id,
        },
    )    

    # 5. Load existing tickets and check for duplicate requests.
    tickets = load_tickets()

    # Return the original ticket for an identical retry.
    for ticket in tickets:
        if (
            ticket["customer_ref"] == customer_ref
            and ticket["request_id"] == request_id
        ):
            if (
                ticket["category"] != category
                or ticket["summary"] != summary.strip()
            ):
                raise ValueError(
                    "Request ID already used with different ticket details."
                )

            return ticket

        # A request ID cannot be reused by another customer.
        if ticket["request_id"] == request_id:
            raise ValueError("Request ID already used.")


    # 6. Construct the ticket.
    now = datetime.now(timezone.utc).isoformat()

    ticket = SupportTicket(
        ticket_id=f"TKT-{uuid4().hex[:12].upper()}",
        customer_ref=customer_ref,
        category=category,
        summary=summary.strip(),
        assigned_team=assigned_team,
        status="OPEN",
        request_id=request_id,
        created_at=now,
        updated_at=now,
    )

    # 7. Persist and return the ticket.
    ticket_record = asdict(ticket)
    tickets.append(ticket_record)
    save_tickets(tickets)

    return ticket_record

# retrieve a specific ticket using ticket's request_id and customer ref
def get_ticket(ticket_id: str, customer_ref: str) -> dict:
    """Retrieve a ticket belonging to the specified customer."""

    if not isinstance(ticket_id, str) or not ticket_id.strip():
        raise ValueError("Ticket ID must be a non-empty string.")

    if not isinstance(customer_ref, str) or not customer_ref.strip():
        raise ValueError("Customer reference must be a non-empty string.")

    tickets = load_tickets()

    for ticket in tickets:
        if ticket["ticket_id"] == ticket_id:
            if ticket["customer_ref"] != customer_ref:
                raise ValueError(
                    "Ticket not found for the specified customer."
                )

            return ticket

    raise ValueError("Ticket does not exist in repository")


def escalate_ticket(
    ticket_id: str,
    customer_ref: str,
    reason: str,
    request_id: str,
    confirmation_token: str,
) -> dict:
    """Escalate an OPEN ticket, safely handling repeated requests."""

    if not isinstance(reason, str) or not reason.strip():
        raise ValueError("Escalation reason must be a non-empty string.")

    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError("Request ID must be a non-empty string.")

    # Validate existence and ownership.
    get_ticket(ticket_id, customer_ref)

    consume_confirmation(
        token=confirmation_token,
        action="escalate_ticket",
        arguments={
            "ticket_id": ticket_id,
            "customer_ref": customer_ref,
            "reason": reason,
            "request_id": request_id,
        },
    )

    tickets = load_tickets()

    for existing_ticket in tickets:
        if (
            existing_ticket["ticket_id"] != ticket_id
            and existing_ticket.get("escalation_request_id") == request_id
        ):
            raise ValueError(
                "Escalation request ID already used for another ticket."
            )

    for ticket in tickets:
        if ticket["ticket_id"] != ticket_id:
            continue

        # Identical retry: return the already-escalated ticket.
        if ticket.get("escalation_request_id") == request_id:
            if ticket.get("escalation_reason") != reason.strip():
                raise ValueError(
                    "Request ID already used with different escalation details."
                )
            return ticket

        # A different request cannot repeat an escalation.
        if ticket["status"] != "OPEN":
            raise ValueError(
                f"Cannot escalate ticket with status: {ticket['status']}"
            )

        ticket["status"] = "ESCALATED"
        ticket["escalation_reason"] = reason.strip()
        ticket["escalation_request_id"] = request_id
        ticket["updated_at"] = datetime.now(timezone.utc).isoformat()

        save_tickets(tickets)
        return ticket

    raise ValueError("Ticket not found for the specified customer.")


