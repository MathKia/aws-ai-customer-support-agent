from src.ticket_rules import get_assigned_team

def test_fibre_ticket_routing():
    #Arrange
    category = "FIBRE_CONNECTIVITY" #input
    expected_team = "Fibre Technical Support"   #expected result

    #Act
    actual_team = get_assigned_team(category)

    #Assert
    assert actual_team == expected_team

import pytest

def test_invalid_category():
    # test fake category to ensure an error is raised
    with pytest.raises(ValueError):
        get_assigned_team("PAYMENT REFUND")