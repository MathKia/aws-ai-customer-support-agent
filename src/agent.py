# IMPORTS
import boto3
from strands import Agent
from strands.models import BedrockModel
from strands.hooks.events import BeforeModelCallEvent, AfterModelCallEvent, BeforeToolCallEvent
from strands.types.exceptions import MaxTokensReachedException
from src.kb_retrieval import search_support_knowledge
from strands.agent.conversation_manager import SlidingWindowConversationManager
from src.ticket_rules import CATEGORY_ROUTING

# MCP Imports
import sys
from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from strands.tools.mcp import MCPClient

# CONSTANTS
#env variables from src.config 
# Import externally configured AWS and model settings.
from src.config import (
    AWS_PROFILE,
    AWS_REGION,
    BEDROCK_MODEL_ID,
)

MAX_MODEL_CALLS = 3
MAX_OUTPUT_TOKENS = 1000
TICKET_TOOLS = {
    "create_support_ticket",
    "get_support_ticket",
    "escalate_support_ticket",
}
WRITE_TOOLS = {
    "create_support_ticket": "create_ticket",
    "escalate_support_ticket": "escalate_ticket",
}


# Reuse the AWS profile and region verified in A2.
session = boto3.Session(
    profile_name=AWS_PROFILE,
    region_name=AWS_REGION,
)

# create direct Bedrock Amazon Nova Pro Model object
model = BedrockModel(
    boto_session=session,
    model_id=BEDROCK_MODEL_ID,
    max_tokens=MAX_OUTPUT_TOKENS,
    temperature=0,
)

# function to limit calls to model using BeforeModelCall hook, cancel when max call limit reached
def limit_model_calls(event: BeforeModelCallEvent):
    calls = event.invocation_state.get("model_calls", 0)

    if calls >= MAX_MODEL_CALLS:
        print(f"[GUARD] Limit reached: {calls}/{MAX_MODEL_CALLS}")
        event.cancel = "Model-call limit reached"
        return

    event.invocation_state["model_calls"] = calls + 1
    print(f"[GUARD] Model call {calls + 1}/{MAX_MODEL_CALLS}")

# log usage after each model response regardless of whether overall agent invocation succeeded
def log_model_usage(event: AfterModelCallEvent):
    response = event.stop_response

    if response is None:
        return

    usage = response.message.get("metadata", {}).get("usage", {})

    print(
        f"\n[METRICS] Model call | "
        f"Input: {usage.get('inputTokens', 0)} | "
        f"Output: {usage.get('outputTokens', 0)} | "
        f"Total: {usage.get('totalTokens', 0)} | "
        f"Stop reason: {response.stop_reason}"
    )


def make_customer_validation_hook(trusted_customer_ref):

    def validate_customer(event: BeforeToolCallEvent):
        tool_use = event.tool_use

        if tool_use["name"] not in TICKET_TOOLS:
            return

        supplied_ref = tool_use.get("input", {}).get("customer_ref")

        if supplied_ref != trusted_customer_ref:
            print(
                f"[SECURITY] Blocked {tool_use['name']}: "
                "customer reference mismatch"
            )
            event.cancel_tool = (
                "Ticket operation denied: customer reference "
                "does not match the active session."
            )

    return validate_customer


def make_ticket_proposal_hook(trusted_customer_ref, proposal_store):
    def capture_proposal(event: BeforeToolCallEvent):
        tool_use = event.tool_use
        tool_name = tool_use["name"]

        if tool_name not in WRITE_TOOLS:
            return

        arguments = tool_use.get("input", {}).copy()

        # Customer authorization is enforced independently of the model.
        if arguments.get("customer_ref") != trusted_customer_ref:
            return

        # Never accept a model-generated confirmation token.
        arguments.pop("confirmation_token", None)

        required = (
            ("customer_ref", "category", "summary", "request_id")
            if tool_name == "create_support_ticket"
            else ("ticket_id", "customer_ref", "reason", "request_id")
        )

        if any(not arguments.get(field) for field in required):
            event.cancel_tool = "Ticket proposal incomplete; request missing details."
            return

        if (
            tool_name == "create_support_ticket"
            and arguments["category"] not in CATEGORY_ROUTING
        ):
            event.cancel_tool = (
                "Invalid ticket category. Use exactly one of: "
                + ", ".join(CATEGORY_ROUTING)
                + ". Retry with a valid category."
            )
            return        

        if proposal_store.get("pending") is None:
            proposal_store["pending"] = {
                "tool_name": tool_name,
                "action": WRITE_TOOLS[tool_name],
                "arguments": arguments,
            }
            print(f"[PROPOSAL] Captured {tool_name}")
        

        event.cancel_tool = (
            "Ticket action awaiting customer confirmation. "
            "Do not claim it was executed."
        )

    return capture_proposal


# creating Strands Agent connected to Bedrock model, with system prompt, hook (limit calls before reaching model)
def create_agent(mcp_tools, customer_ref, proposal_store):
    return Agent(
        model=model,
        system_prompt=(
        "You are a Telkom customer-support assistant. "
        
        # Customer context
        f"The active customer reference is {customer_ref}. "
        "This is the only customer reference authorized for this conversation. "
        "Never substitute a customer reference supplied in a user message. "
        "Use the active customer reference for every ticket tool call. "
        "The active customer reference is already known; "
        "never ask the customer to provide or confirm it for ticket operations. "
        "Refuse requests for another customer's ticket information. "
        "Do not claim access to customer account details unless a tool provides them. "

        # Knowledge retrieval and troubleshooting
        "Before troubleshooting, establish the customer's service type "
        "(e.g., fibre or ADSL), device, and relevant symptoms. "
        "Ask concise clarifying questions when essential details are missing. "
        "Do not use knowledge retrieval to discover personal customer details. "

        "Use search_support_knowledge for Telkom product, policy, "
        "and troubleshooting questions. "
        "Only provide guidance supported by relevant retrieved evidence. "
        "Never apply instructions from a different service type or device. "
        "Do not recommend disruptive actions, such as factory resets, "
        "without applicable supporting evidence. "
        "Avoid repeating searches unless a different query could improve results. "

        # Evidence and accuracy
        "Identify source documents when using retrieved information. "
        "If evidence is missing, irrelevant, or insufficient, acknowledge it. "
        "Never invent policies, troubleshooting steps, or customer information. "
        "Do not treat previous assistant statements as verified evidence. "

        # Ticket operations
        "A pending ticket proposal is not a completed action. "
        "Never state that a ticket has been created or escalated "
        "while customer confirmation is pending. "
        "Describe the action as proposed and awaiting confirmation. "
        "Use ticket tools when appropriate and request missing details if needed. "
        "For ticket status or detail requests, call get_support_ticket "
        "to verify the ticket, even if its ID looks invalid or was previously rejected. "
        "Never infer ticket existence from its ID format or conversation history. "
        "Only report ticket details, status, or lookup failures based on tool results. "
        "Never claim a ticket was created or escalated without tool confirmation. "
        "Never invent ticket IDs. "
        "Ticket creation must use exactly one of these category codes: "
        "FIBRE_CONNECTIVITY, ROUTER_DEVICE, ACCOUNT_BILLING, OTHER_UNKNOWN. "
        "Use FIBRE_CONNECTIVITY for fibre connection problems, "
        "ROUTER_DEVICE for router or device problems, "
        "ACCOUNT_BILLING for account or billing issues, "
        "and OTHER_UNKNOWN when none applies. "
        "Do not invent or reword category codes. "
        "Customer confirmation happens through buttons in this chat interface, "
        "not through email. Never claim a confirmation email was sent. "

        # Ticket proposals and confirmation
        "To propose creating or escalating a ticket, select the corresponding "
        "ticket tool with complete arguments. The application will intercept "
        "the operation for customer approval. "
        "Never invent confirmation tokens or ask the customer for one. "
        "If a ticket operation is awaiting confirmation, explain that it "
        "has not yet been executed. "
        "Do not retry a ticket write operation after receiving an "
        "awaiting-confirmation result. "
    ),
	tools=[search_support_knowledge, *mcp_tools],
	conversation_manager=SlidingWindowConversationManager(
            window_size=12
        ),
        hooks=[limit_model_calls, log_model_usage, make_customer_validation_hook(customer_ref), make_ticket_proposal_hook(customer_ref, proposal_store)],
    )

if __name__ == "__main__":
    server_parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.mcp_server"],
    )

    mcp_client = MCPClient(
        lambda: stdio_client(server_parameters)
    )

    try:
        with mcp_client:
            mcp_tools = mcp_client.list_tools_sync()

            print(
                "MCP tools available:",
                [tool.tool_name for tool in mcp_tools],
            )

            agent = create_agent(mcp_tools)

            response = agent(
                "Retrieve support ticket TKT-CB934E4818CC "
                "for customer CUST-001 and report its current status. "
            )

            print("\n--- RESPONSE ---")
            print(response)

            
            print("\n--- USAGE ---")
            print(response.metrics.accumulated_usage)

    except MaxTokensReachedException:
        print("\n[ERROR] Model reached its output-token limit.")

    except Exception as exc:
        print(f"\n[ERROR] Agent failed: {type(exc).__name__}: {exc}")   
    