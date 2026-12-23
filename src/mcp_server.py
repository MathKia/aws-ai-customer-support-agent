# imports
from mcp.server.mcpserver import MCPServer

from src.ticket_service import (
    create_ticket,
    get_ticket,
    escalate_ticket,
)

# set up MCPServer object with name and description
server = MCPServer(
    name="mvp2-support-tickets",
    description="Local customer-support ticket operations",
)


# register create_ticket operation to MCP server with server-tool decorator
@server.tool()
def create_support_ticket(
    customer_ref: str,
    category: str,
    summary: str,
    request_id: str,
    confirmation_token: str,
) -> dict:
    """Create a support ticket after application-issued confirmation."""
    try:
        return create_ticket(
            customer_ref=customer_ref,
            category=category,
            summary=summary,
            request_id=request_id,
            confirmation_token=confirmation_token,
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "error": f"{type(exc).__name__}: {exc}",
        }


# register get_ticket operation to MCP server with server-tool decorator
@server.tool()
def get_support_ticket(
    ticket_id: str,
    customer_ref: str,
) -> dict:
    """Retrieve a support ticket belonging to the specified customer."""
    return get_ticket(
        ticket_id=ticket_id,
        customer_ref=customer_ref,
    )

# register escalate_ticket operation to MCP server with server-tool decorator
@server.tool()
def escalate_support_ticket(
    ticket_id: str,
    customer_ref: str,
    reason: str,
    request_id: str,
    confirmation_token: str,
) -> dict:
    """Escalate an existing support ticket after application-issued confirmation."""
    return escalate_ticket(
        ticket_id=ticket_id,
        customer_ref=customer_ref,
        reason=reason,
        request_id=request_id,
        confirmation_token=confirmation_token,
    )


if __name__ == "__main__":
    # starts MCP server, use stdin + stout exchange msgs with MCP client (no HTTP)
    # stdio built-in MCPServer 
    server.run(transport="stdio")
