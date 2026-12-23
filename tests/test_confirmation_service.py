import pytest
from copy import deepcopy
from filelock import FileLock
import src.confirmation_service as confirmation_service


@pytest.fixture
def confirmation_store(monkeypatch, tmp_path):
    """Provide isolated confirmation storage for each test."""

    # Create a fresh in-memory store for each test.
    store = {}

    def fake_load():
        # Return an independent copy to simulate reading JSON data.
        return deepcopy(store)

    def fake_save(confirmations):
        # Replace stored records to simulate saving JSON data.
        store.clear()
        store.update(deepcopy(confirmations))

    # Replace the real repository functions with test functions.
    monkeypatch.setattr(
        confirmation_service, "load_confirmations", fake_load
    )

    monkeypatch.setattr(
        confirmation_service, "save_confirmations", fake_save
    )

    # Use a temporary lock file instead of the application's real lock.
    monkeypatch.setattr(
        confirmation_service,
        "CONFIRMATION_LOCK",
        FileLock(str(tmp_path / "confirmations.lock")),
    )

    # Expose the fake storage so tests can inspect saved records.
    return store

# tests invalid token gets rejected and raises error
def test_invalid_confirmation_token(confirmation_store):
    # Arrange
    invalid_token = "not-a-real-token"
    action = "create_ticket"
    arguments = {"customer_ref": "CUST-001"}

    # Act and Assert
    with pytest.raises(ValueError, match="Invalid confirmation token"):
        confirmation_service.consume_confirmation(
            invalid_token,
            action,
            arguments,
        )


# tests a successful operation and application correctly changes its internal state
def test_valid_confirmation_token(confirmation_store):
    # Arrange: define an approved action and its arguments.
    action = "create_ticket"
    arguments = {"customer_ref": "CUST-001"}

    # Issue a real confirmation token using the service.
    token = confirmation_service.issue_confirmation(
        action, arguments
    )

    # Verify that the token was stored and has not been used.
    assert token in confirmation_store
    assert confirmation_store[token]["used"] is False

    # Act: consume the token using the approved action and arguments.
    confirmation_service.consume_confirmation(
        token, action, arguments
    )

    # Assert: verify that the token is now marked as used.
    assert confirmation_store[token]["used"] is True


# a token issued for one operation cannot authorize a different operation.
def test_confirmation_action_mismatch(confirmation_store):
    # Arrange: issue a token specifically for ticket creation.
    arguments = {"customer_ref": "CUST-001"}

    token = confirmation_service.issue_confirmation(
        "create_ticket", arguments
    )

    # Act and Assert: attempt to use the token for escalation.
    with pytest.raises(
        ValueError, match="Confirmation action mismatch"
    ):
        confirmation_service.consume_confirmation(
            token, "escalate_ticket", arguments
        )

    # Verify that the rejected attempt did not consume the token.
    assert confirmation_store[token]["used"] is False


# tests protection against someone reusing consumed token (token replay)
def test_confirmation_token_reuse(confirmation_store):
    # Arrange: issue a valid confirmation token.
    action = "create_ticket"
    arguments = {"customer_ref": "CUST-001"}

    token = confirmation_service.issue_confirmation(
        action, arguments
    )

    # Consume the token successfully for the first time.
    confirmation_service.consume_confirmation(
        token, action, arguments
    )

    # Act and Assert: attempt to consume the same token again.
    with pytest.raises(
        ValueError, match="Confirmation token already used"
    ):
        confirmation_service.consume_confirmation(
            token, action, arguments
        )

    # Verify that the token remains marked as used.
    assert confirmation_store[token]["used"] is True


# fake waiting 5 mins (expiration time) to test 'expired' token cannot be used
def test_confirmation_token_expiry(confirmation_store):
    # Arrange: issue a valid confirmation token.
    action = "create_ticket"
    arguments = {"customer_ref": "CUST-001"}

    token = confirmation_service.issue_confirmation(
        action, arguments
    )

    # Simulate an expired token by setting its expiry in the past.
    confirmation_store[token]["expires_at"] = 0

    # Act and Assert: verify that the expired token is rejected.
    with pytest.raises(
        ValueError, match="Confirmation token expired"
    ):
        confirmation_service.consume_confirmation(
            token, action, arguments
        )

    # Verify that the expired token was not consumed.
    assert confirmation_store[token]["used"] is False


#test undefined operations (not in ticket_service.py) get rejected
def test_unsupported_confirmation_action(confirmation_store):
    # Arrange: define an action that is not explicitly allowed.
    action = "delete_ticket"
    arguments = {"customer_ref": "CUST-001"}

    # Act and Assert: verify that the service refuses to issue a token.
    with pytest.raises(
        ValueError, match="Unsupported action"
    ):
        confirmation_service.issue_confirmation(
            action, arguments
        )

    # Verify that no confirmation record was created.
    assert confirmation_store == {}


# tests customer provided arguments cannot be modified after confirmation
def test_confirmation_arguments_mismatch(confirmation_store):
    # Arrange: issue a token for the approved customer.
    approved_arguments = {"customer_ref": "CUST-001"}

    token = confirmation_service.issue_confirmation(
        "create_ticket", approved_arguments
    )

    # Simulate an unauthorized modification of the arguments.
    modified_arguments = {"customer_ref": "CUST-002"}

    # Act and Assert: reject the modified arguments.
    with pytest.raises(
        ValueError, match="Confirmation arguments mismatch"
    ):
        confirmation_service.consume_confirmation(
            token, "create_ticket", modified_arguments
        )

    # Verify that the rejected attempt did not consume the token.
    assert confirmation_store[token]["used"] is False

    