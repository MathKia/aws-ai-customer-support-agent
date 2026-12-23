from dataclasses import dataclass
from typing import Literal

TicketCategory = Literal[
    "FIBRE_CONNECTIVITY",
    "ROUTER_DEVICE",
    "ACCOUNT_BILLING",
    "OTHER_UNKNOWN",
]

TicketStatus = Literal[
    "OPEN",
    "ESCALATED",
    "RESOLVED",
]


@dataclass
class SupportTicket:
    ticket_id: str
    customer_ref: str
    category: TicketCategory
    summary: str
    assigned_team: str
    status: TicketStatus
    request_id: str
    created_at: str
    updated_at: str
    escalation_reason: str | None = None
    escalation_request_id: str | None = None
