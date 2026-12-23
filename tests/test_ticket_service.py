import pytest
import src.ticket_service as ticket_service
import src.ticket_repository as ticket_repository


@pytest.fixture
def ticket_environment(monkeypatch, tmp_path):
    """Create an isolated environment for ticket service tests."""

    # Redirect ticket storage to a temporary directory.
    monkeypatch.setattr(
        ticket_repository, "DATA_DIR", tmp_path
    )

    # Prevent tests from accessing the application's real tickets.
    monkeypatch.setattr(
        ticket_repository,
        "TICKETS_FILE",
        tmp_path / "tickets.json",
    )

    # Provide predictable synthetic customer records.
    monkeypatch.setattr(
        ticket_service,
        "load_customers",
        lambda: [
            {"customer_ref": "CUST-001"},
            {"customer_ref": "CUST-002"},
        ],
    )

    # Simulate successful confirmation validation.
    # Confirmation security is tested separately in its own test file.
    monkeypatch.setattr(
        ticket_service,
        "consume_confirmation",
        lambda **kwargs: None,
    )


@pytest.fixture
def sample_ticket(ticket_environment):
    """Create a valid OPEN ticket for tests that require one."""

    # Create a ticket belonging to the first synthetic customer.
    return ticket_service.create_ticket(
        customer_ref="CUST-001",
        category="FIBRE_CONNECTIVITY",
        summary="Fibre connection keeps disconnecting.",
        request_id="REQ-001",
        confirmation_token="test-token",
    )

# 8 test functions
# Test 1 — Successful ticket creation
def test_create_ticket(sample_ticket):
    # Verify that the ticket has the correct initial properties.
    assert sample_ticket["customer_ref"] == "CUST-001"
    assert sample_ticket["status"] == "OPEN"
    assert sample_ticket["category"] == "FIBRE_CONNECTIVITY"
    assert sample_ticket["assigned_team"] == "Fibre Technical Support"

    # Verify that a ticket identifier was generated.
    assert sample_ticket["ticket_id"].startswith("TKT-")

    # Verify that the ticket was persisted to temporary storage.
    stored_tickets = ticket_repository.load_tickets()

    assert len(stored_tickets) == 1
    assert stored_tickets[0] == sample_ticket


# Test 2 — Successful ticket retrieval
def test_get_ticket(sample_ticket):
    # Act: retrieve the ticket using its owner's customer reference.
    retrieved_ticket = ticket_service.get_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
    )

    # Assert: verify that the correct ticket was returned.
    assert retrieved_ticket == sample_ticket


# Test 3 — Cross-customer retrieval
def test_cross_customer_ticket_retrieval(sample_ticket):
    # Attempt to retrieve customer 001's ticket as customer 002.
    with pytest.raises(
        ValueError,
        match="Ticket not found for the specified customer",
    ):
        ticket_service.get_ticket(
            ticket_id=sample_ticket["ticket_id"],
            customer_ref="CUST-002",
        )


# Test 4 — Cross-customer escalation
# tests ownership enforcement at the backend, independently of whether the AI agent behaves correctly
def test_cross_customer_ticket_escalation(sample_ticket):
    # Attempt to escalate a ticket belonging to another customer.
    with pytest.raises(
        ValueError,
        match="Ticket not found for the specified customer",
    ):
        ticket_service.escalate_ticket(
            ticket_id=sample_ticket["ticket_id"],
            customer_ref="CUST-002",
            reason="Connection remains unstable.",
            request_id="ESC-001",
            confirmation_token="test-token",
        )

    # Verify that the unauthorized operation did not modify the ticket.
    stored_ticket = ticket_service.get_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
    )

    assert stored_ticket == sample_ticket
    assert stored_ticket["status"] == "OPEN"


#Successful escalation
def test_escalate_ticket(sample_ticket):
    # Act: escalate an OPEN ticket belonging to the correct customer.
    escalated_ticket = ticket_service.escalate_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
        reason="Troubleshooting did not resolve the issue.",
        request_id="ESC-001",
        confirmation_token="test-token",
    )

    # Assert: verify the expected state transition.
    assert escalated_ticket["status"] == "ESCALATED"

    # Verify that escalation details were recorded.
    assert escalated_ticket["escalation_request_id"] == "ESC-001"
    assert escalated_ticket["escalation_reason"] == (
        "Troubleshooting did not resolve the issue."
    )

    # Verify that the updated state was persisted.
    stored_ticket = ticket_service.get_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
    )

    assert stored_ticket == escalated_ticket

#Test 6 — Repeated escalation
def test_repeated_escalation(sample_ticket):
    # Arrange: escalate the ticket successfully.
    escalated_ticket = ticket_service.escalate_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
        reason="Issue remains unresolved.",
        request_id="ESC-001",
        confirmation_token="test-token",
    )

    # Attempt a second escalation using a different request ID.
    with pytest.raises(
        ValueError,
        match="Cannot escalate ticket with status: ESCALATED",
    ):
        ticket_service.escalate_ticket(
            ticket_id=sample_ticket["ticket_id"],
            customer_ref="CUST-001",
            reason="Attempt another escalation.",
            request_id="ESC-002",
            confirmation_token="test-token",
        )

    # Verify that the original escalation details remain unchanged.
    stored_ticket = ticket_service.get_ticket(
        ticket_id=sample_ticket["ticket_id"],
        customer_ref="CUST-001",
    )

    assert stored_ticket == escalated_ticket


#Test 7 — Identical creation retry
# tests idempotency: repeating the same business request should not create another ticket
def test_duplicate_ticket_request(sample_ticket):
    # Repeat the original ticket creation request.
    duplicate_ticket = ticket_service.create_ticket(
        customer_ref="CUST-001",
        category="FIBRE_CONNECTIVITY",
        summary="Fibre connection keeps disconnecting.",
        request_id="REQ-001",
        confirmation_token="test-token",
    )

    # Verify that the original ticket is returned.
    assert duplicate_ticket == sample_ticket

    # Verify that no additional ticket was created.
    stored_tickets = ticket_repository.load_tickets()

    assert len(stored_tickets) == 1


#Test 8 — Conflicting duplicate request
def test_conflicting_duplicate_request(sample_ticket):
    # Reuse an existing request ID with different ticket details.
    with pytest.raises(
        ValueError,
        match="Request ID already used with different ticket details",
    ):
        ticket_service.create_ticket(
            customer_ref="CUST-001",
            category="FIBRE_CONNECTIVITY",
            summary="A completely different connectivity issue.",
            request_id="REQ-001",
            confirmation_token="test-token",
        )

    # Verify that the original ticket remains unchanged.
    stored_tickets = ticket_repository.load_tickets()

    assert len(stored_tickets) == 1
    assert stored_tickets[0] == sample_ticket



