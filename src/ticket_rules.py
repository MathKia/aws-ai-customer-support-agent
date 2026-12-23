# Approved issue categories and their assigned support teams in dictionary
CATEGORY_ROUTING = {
    "FIBRE_CONNECTIVITY": "Fibre Technical Support",
    "ROUTER_DEVICE": "Device Support",
    "ACCOUNT_BILLING": "General Customer Support",
    "OTHER_UNKNOWN": "General Customer Support",
}

def get_assigned_team(category: str) -> str:
    """Return the assigned team for an approved issue category."""
    if category not in CATEGORY_ROUTING:
        raise ValueError(f"Unsupported issue category: {category}")

    return CATEGORY_ROUTING[category]