"""Minimal Telkom support page: customer selection and chat."""
# Count requested tools by name.
from collections import Counter
# Import a high-resolution timer for measuring execution duration.
from time import perf_counter

import re
import sys
import json
from pathlib import PurePosixPath

import streamlit as st
from mcp import StdioServerParameters
from mcp.client.stdio import stdio_client
from strands.tools.mcp import MCPClient

from src.conversation_manager import CustomerConversation

from uuid import uuid4
from src.confirmation_service import issue_confirmation

# CONSTANTS
#env vars from src.config
# Import model pricing from the shared configuration module.
# Optional model pricing in USD per one million tokens.
# Pricing is configured externally to avoid hardcoding changing AWS rates.
from src.config import (
    INPUT_PRICE_PER_MILLION,
    OUTPUT_PRICE_PER_MILLION,
)

CUSTOMERS = ["CUST-001", "CUST-002"]


def clean_response(text: str) -> str:
    """Remove reasoning tags from customer-visible responses."""
    return re.sub(
        r"<thinking\b[^>]*>.*?</thinking\s*>",
        "",
        text,
        flags=re.DOTALL | re.IGNORECASE,
    ).strip()

def extract_sources(messages):
    """Extract unique KB document sources from Strands tool messages."""
    tool_names = {}
    sources = []
    seen = set()

    for message in messages:
        for block in message.get("content", []):
            tool_use = block.get("toolUse")

            if tool_use:
                tool_names[tool_use["toolUseId"]] = tool_use["name"]

            tool_result = block.get("toolResult")

            if not tool_result:
                continue

            tool_id = tool_result.get("toolUseId")

            if tool_names.get(tool_id) != "search_support_knowledge":
                continue

            if tool_result.get("status") != "success":
                continue

            for content in tool_result.get("content", []):
                data = content.get("json")

                if data is None and "text" in content:
                    try:
                        data = json.loads(content["text"])
                    except (ValueError, TypeError):
                        continue

                if not isinstance(data, dict):
                    continue

                if data.get("status") != "success":
                    continue

                for passage in data.get("results", []):
                    location = passage.get("location", {})

                    uri = location.get("s3Location", {}).get("uri")

                    if not uri or uri in seen:
                        continue

                    seen.add(uri)
                    sources.append({
                        "name": PurePosixPath(uri).name,
                        "uri": uri,
                    })

    return sources


def render_sources(sources):
    if not sources:
        return

    with st.expander(f"Retrieved sources ({len(sources)})"):
        for source in sources:
            st.markdown(f"- `{source['name']}`")


def ensure_mcp_tools():
    """Start the existing stdio MCP client once per browser session.

    Tests open this client with ``with mcp_client``, and that calls ``stop()``
    when the block ends. Streamlit reruns this script after every interaction,
    so a ``with`` block would close the server before an agent could call its
    tools. ``start()`` is what ``MCPClient.__enter__`` calls. Keeping that
    started client in session state leaves the session running across reruns.
    """
    if "mcp_client" not in st.session_state:
        server_parameters = StdioServerParameters(
            command=sys.executable,
            args=["-m", "src.mcp_server"],
        )
        mcp_client = MCPClient(lambda: stdio_client(server_parameters))
        mcp_client.start()
        st.session_state.mcp_client = mcp_client

    if "mcp_tools" not in st.session_state:
        st.session_state.mcp_tools = st.session_state.mcp_client.list_tools_sync()

    return st.session_state.mcp_tools


def ensure_conversations(mcp_tools):
    """Keep one CustomerConversation per customer for this browser session."""
    if "conversations" not in st.session_state:
        st.session_state.conversations = {
            customer_ref: CustomerConversation(mcp_tools, customer_ref)
            for customer_ref in CUSTOMERS
        }

    return st.session_state.conversations


def ensure_chat_histories():
    """User-visible transcripts only. These are not the agent's message list."""
    if "chat_histories" not in st.session_state:
        st.session_state.chat_histories = {
            customer_ref: [] for customer_ref in CUSTOMERS
        }

    return st.session_state.chat_histories


# metrics extraction function
def extract_metrics(result, latency_seconds, new_messages):
    """Extract execution metrics for the current agent invocation."""

    # Obtain the native Strands metrics summary.
    summary = result.metrics.get_summary()

    # Select the latest invocation rather than the entire conversation.
    invocations = summary.get("agent_invocations", [])
    latest = invocations[-1] if invocations else {}

    # Extract token consumption for this invocation.
    usage = latest.get("usage", {})

    input_tokens = usage.get("inputTokens")
    output_tokens = usage.get("outputTokens")
    total_tokens = usage.get("totalTokens")

    # Count recorded model execution cycles.
    model_cycles = len(latest.get("cycles", []))

    # Count requested tools from native execution traces rather than
    # conversation history, which may be truncated by the sliding window.
    tool_counts = Counter()

    def inspect_trace(trace):
        """Recursively inspect a trace for model-requested tools."""

        # Model response traces may contain tool-use content blocks.
        message = trace.get("message") or {}

        for block in message.get("content", []):
            tool_use = block.get("toolUse")

            if tool_use:
                tool_counts[tool_use["name"]] += 1

        # Inspect nested execution traces.
        for child in trace.get("children", []):
            inspect_trace(child)

    # Select the root cycle traces for the latest invocation.
    traces = summary.get("traces", [])

    if model_cycles > 0:
        for trace in traces[-model_cycles:]:
            inspect_trace(trace)

    for message in new_messages:
        for block in message.get("content", []):
            tool_use = block.get("toolUse")

            if tool_use:
                tool_counts[tool_use["name"]] += 1

    # Calculate estimated inference cost only when pricing and
    # token usage are available.
    estimated_cost = None

    if (
        INPUT_PRICE_PER_MILLION is not None
        and OUTPUT_PRICE_PER_MILLION is not None
        and input_tokens is not None
        and output_tokens is not None
    ):
        estimated_cost = (
            input_tokens * float(INPUT_PRICE_PER_MILLION)
            + output_tokens * float(OUTPUT_PRICE_PER_MILLION)
        ) / 1_000_000

    # Return a simple dictionary that can be stored in chat history.
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "model_cycles": model_cycles,
        "latency_seconds": latency_seconds,
        "estimated_cost": estimated_cost,
        "requested_tools": dict(tool_counts),
    }


def render_metrics(metrics):
    """Display execution statistics beneath an assistant response."""

    # Skip messages that were not generated by an agent invocation.
    if not metrics:
        return

    with st.expander("AI execution metrics"):

        # Display token consumption.
        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Input tokens",
            metrics["input_tokens"],
        )

        col2.metric(
            "Output tokens",
            metrics["output_tokens"],
        )

        col3.metric(
            "Total tokens",
            metrics["total_tokens"],
        )

        # Display execution duration and model cycles.
        col4, col5, col6 = st.columns(3)

        col4.metric(
            "Response latency",
            f"{metrics['latency_seconds']:.2f}s",
        )

        col5.metric(
            "Model cycles",
            metrics["model_cycles"],
        )

        # Display estimated inference cost when configured.
        cost = metrics["estimated_cost"]

        col6.metric(
            "Est. inference cost",
            f"${cost:.6f}" if cost is not None else "N/A",
        )

        # Display requested tools, including intercepted proposals.
        st.markdown("**Requested tools**")

        if metrics["requested_tools"]:
            for name, count in metrics["requested_tools"].items():
                st.write(f"`{name}` — {count}")
        else:
            st.caption("No tools recorded for this response.")

        # Explain the scope of the cost calculation.
        st.caption(
            "Estimated model inference cost only. "
            "Excludes knowledge retrieval, storage and other AWS charges."
        )


def render_chat_message(message):
    """Render a stored conversation message."""

    with st.chat_message(message["role"]):

        # Display either an error or normal message content.
        if message.get("error"):
            st.error(message["content"])
        else:
            st.markdown(message["content"])

        # Restore sources and metrics for previous assistant responses.
        if message["role"] == "assistant":
            render_sources(message.get("sources", []))
            render_metrics(message.get("metrics"))


def append_turn(chat_history, message):
    chat_history.append(message)
    render_chat_message(message)



def prepare_approved_arguments(proposal, customer_ref):
    """Build the exact arguments authorized by the customer."""
    arguments = proposal["arguments"].copy()
    arguments["customer_ref"] = customer_ref
    arguments["request_id"] = f"req_{uuid4().hex}"
    arguments.pop("confirmation_token", None)
    return arguments


def execute_approved_proposal(proposal, customer_ref, mcp_tools):
    """Issue confirmation and execute the selected MCP tool."""
    arguments = prepare_approved_arguments(proposal, customer_ref)

    token = issue_confirmation(
        action=proposal["action"],
        arguments=arguments,
    )

    tool_arguments = {
        **arguments,
        "confirmation_token": token,
    }

    selected_tool = next(
        (
            tool for tool in mcp_tools
            if tool.tool_name == proposal["tool_name"]
        ),
        None,
    )

    if selected_tool is None:
        raise RuntimeError("Approved MCP tool is unavailable.")

    print(
        f"[CONFIRMED MCP] {proposal['tool_name']} | "
        f"Customer: {customer_ref} | "
        f"Request: {arguments['request_id']}"
    )

    result = st.session_state.mcp_client.call_tool_sync(
        tool_use_id=f"approved_{uuid4().hex}",
        name=proposal["tool_name"],
        arguments=tool_arguments,
    )

    if hasattr(result, "model_dump"):
        result = result.model_dump()

    print(f"[MCP RESULT] {result}")

    return result


def render_ticket_proposal(conversation, customer_ref, mcp_tools, chat_history):
    """Show a pending ticket action and require explicit approval."""
    proposal = conversation.proposal_store.get("pending")

    if proposal is None:
        return

    st.subheader("Pending ticket confirmation")

    arguments = proposal["arguments"]

    if proposal["action"] == "create_ticket":
        st.write("**Action:** Create support ticket")
        st.write(f"**Category:** {arguments['category']}")
        st.write(f"**Summary:** {arguments['summary']}")
    else:
        st.write("**Action:** Escalate support ticket")
        st.write(f"**Ticket:** {arguments['ticket_id']}")
        st.write(f"**Reason:** {arguments['reason']}")

    confirm_col, cancel_col = st.columns(2)

    with confirm_col:
        if st.button("Confirm", key=f"confirm_{customer_ref}"):
            # Clear first to prevent accidental repeat execution.
            conversation.proposal_store["pending"] = None

            try:
                result = execute_approved_proposal(
                    proposal,
                    customer_ref,
                    mcp_tools,
                )

                # The tool result must be inspected before claiming success.
                if result.get("status") != "success":
                    raise RuntimeError(f"MCP operation failed: {result}")

                content = result.get("content", [])
                record = None

                for block in content:
                    if "json" in block:
                        record = block["json"]
                        break
                    if "text" in block:
                        try:
                            record = json.loads(block["text"])
                            break
                        except (ValueError, TypeError):
                            continue
                
                if isinstance(record, dict) and record.get("status") == "error":
                    raise RuntimeError(record.get("error", "Ticket operation failed."))

                if not isinstance(record, dict) or not record.get("ticket_id"):
                    raise RuntimeError("MCP returned no valid ticket record.")

                message = (
                    f"Ticket **{record['ticket_id']}** created successfully."
                    if proposal["action"] == "create_ticket"
                    else f"Ticket **{record['ticket_id']}** escalated successfully."
                )

                chat_history.append({
                    "role": "assistant",
                    "content": message,
                })

                st.success(message)
                st.rerun()

            except Exception as exc:
                st.error(
                    f"Ticket operation failed: {type(exc).__name__}: {exc}"
                )

    with cancel_col:
        if st.button("Cancel", key=f"cancel_{customer_ref}"):
            conversation.proposal_store["pending"] = None

            # Synchronize the confirmed application action with the agent's
            # conversation history so subsequent requests can reference the ticket.
            conversation.agent.messages.append({
                "role": "user",
                "content": [{
                    "text": (
                        "[APPLICATION STATE UPDATE] "
                        f"The customer confirmed the {proposal['action']} action. "
                        f"The application successfully executed it. "
                        f"Ticket ID: {ticket_id}. "
                        "Use this ticket ID when the customer refers to this ticket."
                    )
                }],
            })

            message = "Ticket action cancelled. No changes were made."
            chat_history.append({
                "role": "assistant",
                "content": message,
            })

            st.info(message)
            st.rerun()


st.set_page_config(page_title="Telkom Support Assistant")
st.title("Telkom Support Assistant")

try:
    mcp_tools = ensure_mcp_tools()
except Exception as exc:
    st.error(
        "Could not start the ticket MCP server: "
        f"{type(exc).__name__}: {exc}"
    )
    st.stop()

conversations = ensure_conversations(mcp_tools)
chat_histories = ensure_chat_histories()

customer_ref = st.sidebar.selectbox("Customer", CUSTOMERS)
conversation = conversations[customer_ref]
chat_history = chat_histories[customer_ref]

st.write(f"Active customer: {conversation.customer_ref}")

for message in chat_history:
    render_chat_message(message)
    
render_ticket_proposal(
    conversation,
    customer_ref,
    mcp_tools,
    chat_history,
)

# chat_input returns a value only on the submit rerun, so send() runs once.
prompt = st.chat_input("Message", key=f"chat_input_{customer_ref}")
if prompt:
    append_turn(chat_history, {"role": "user", "content": prompt})

    with st.chat_message("assistant"):
        with st.spinner("Generating a response..."):
            try:
                # Record the current conversation boundary.
                start_index = len(conversation.agent.messages)

                # Start measuring the agent execution time.
                start_time = perf_counter()

                # Execute the agent and obtain its response.
                result = conversation.send(prompt)

                # Calculate the elapsed execution time in seconds.
                # latency measurement includes the agent's model calls, tool execution and orchestration overhead during conversation.send()
                latency_seconds = perf_counter() - start_time

                # # Inspect native Strands metrics.
                # print("\n--- NATIVE STRANDS METRICS ---")
                # print("Token usage:", result.metrics.accumulated_usage)
                # print("Metrics summary:", result.metrics.get_summary())
                # print(f"Response latency: {latency_seconds:.3f}s")

                # Inspect only messages added by this invocation.
                new_messages = conversation.agent.messages[start_index:]

                ## TEMPORARY v
                # Log tool calls for this interaction
                for message in new_messages:
                    for block in message.get("content", []):
                        tool_use = block.get("toolUse")

                        if tool_use:
                            args = tool_use.get("input", {}).copy()
                            args.pop("confirmation_token", None)

                            print(f"[TOOL CALL] {tool_use['name']} | Args: {args}")
                ## TEMPORARY ^

                reply = clean_response(str(result))
                sources = extract_sources(new_messages)
                # Extract the execution metrics for this response.
                metrics = extract_metrics(
                    result,
                    latency_seconds,
                    new_messages,
                )

            except Exception as exc:
                reply = None
                sources = []
                # No completed invocation metrics are available for this failed response.
                metrics = None
                error_text = (
                    "The assistant could not complete this request: "
                    + f"{type(exc).__name__}: {exc}"
                )

        if reply is None:
            st.error(error_text)
            chat_history.append({
                "role": "assistant",
                "content": error_text,
                "error": True,
            })
        else:
            if not reply:
                reply = "The assistant returned no text."

            # Display the assistant response and supporting information.
            st.markdown(reply)
            render_sources(sources)
            render_metrics(metrics)

            # Persist the response, sources and metrics across Streamlit reruns.
            chat_history.append({
                "role": "assistant",
                "content": reply,
                "sources": sources,
                "metrics": metrics,
            })
        
    if conversation.proposal_store.get("pending") is not None:
        st.rerun()