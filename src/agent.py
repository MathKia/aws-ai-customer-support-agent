# IMPORTS
import boto3
from strands import Agent
from strands.models import BedrockModel
from strands.hooks.events import BeforeModelCallEvent, AfterModelCallEvent
from strands.types.exceptions import MaxTokensReachedException
from kb_retrieval import search_support_knowledge

# CONSTANTS
MAX_MODEL_CALLS = 3
MAX_OUTPUT_TOKENS = 1000

# Reuse the AWS profile and region verified in A2.
session = boto3.Session(
    profile_name="iamadmin-general",
    region_name="us-east-1",
)

# create direct Bedrock Amazon Nova Pro Model object
model = BedrockModel(
    boto_session=session,
    model_id="amazon.nova-pro-v1:0",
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

# creating Strands Agent connected to Bedrock model, with system prompt, hook (limit calls before reaching model)
agent = Agent(
    model=model,
    system_prompt=(
        "You are a Telkom customer-support assistant. "
        "Use search_support_knowledge to retrieve evidence before answering "
        "questions about Telkom products, policies, or troubleshooting. "
        "Base factual answers on retrieved evidence and identify the source document. "
        "If retrieval fails or evidence is insufficient, say so. "
        "Never invent policies, troubleshooting steps, or customer information."
    ),
    tools=[search_support_knowledge],
    hooks=[limit_model_calls, log_model_usage],
)

if __name__ == "__main__":
    print("\nAgent response coming:\n")
    try:
        response = agent(
             "According to the Telkom Self-Diagnosis guide, "
             "give three steps for troubleshooting slow internet."
        )
   
        print("\n\n--- METRICS ---")
        print(response.metrics)

        print("\n\n--- USAGE ---")
        print(response.metrics.accumulated_usage)
    
    except MaxTokensReachedException:
        print("\n[ERROR] Model reached its output-token limit.")
        print("[ERROR] The response is incomplete.")

    except Exception as exc:
        print(f"\n[ERROR] Agent failed: {type(exc).__name__}: {exc}")

   
    