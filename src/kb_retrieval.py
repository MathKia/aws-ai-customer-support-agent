# imports
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from strands import tool

# CONSTANTS
# Import externally configured AWS and model settings.
from src.config import (
    AWS_PROFILE,
    AWS_REGION,
    KNOWLEDGE_BASE_ID,
)

# connect to AWS via boto
session = boto3.Session(
    profile_name=AWS_PROFILE,
    region_name=AWS_REGION,
)

# create bedrock agent runtime client
client = session.client("bedrock-agent-runtime")

# retrieve knowledge tool function to query KB
def retrieve_knowledge(query: str) -> dict:
    # Return a meaningful error when the Knowledge Base is not configured.
    if not KNOWLEDGE_BASE_ID:
        return {
            "status": "error",
            "results": [],
            "message": "KNOWLEDGE_BASE_ID is not configured.",
        }

    if not query.strip():
        return {
            "status": "no_results",
            "results": [],
            "message": "The retrieval query is empty.",
        }

    try:
        response = client.retrieve(
            knowledgeBaseId=KNOWLEDGE_BASE_ID,
            retrievalQuery={"text": query},
            retrievalConfiguration={
                "vectorSearchConfiguration": {
                    "numberOfResults": 5
                }
            },
        )
    except (BotoCoreError, ClientError) as exc:
        return {
            "status": "error",
            "results": [],
            "message": f"Knowledge Base retrieval failed: {type(exc).__name__}",
        }

    results = [
        {
            "text": item.get("content", {}).get("text", ""),
            "score": item.get("score"),
            "location": item.get("location", {}),
        }
        for item in response.get("retrievalResults", [])
    ]

    return {
        "status": "success" if results else "no_results",
        "results": results,
        "message": f"Retrieved {len(results)} passages.",
    }

#register the retrieve knowledge function as a Strands tool, provide info so Strands understand how to use tool
@tool
def search_support_knowledge(query: str) -> dict:
    """Search the Telkom customer-support knowledge base.

    Use this tool to retrieve documented troubleshooting steps,
    service information, and customer-support policies.

    Args:
        query: A specific customer-support question or search query.
    """ 
    print(f"\n[TOOL] search_support_knowledge called: {query}")
    result = retrieve_knowledge(query)

    print(
        f"[TOOL] Status: {result['status']} | "
        f"Passages: {len(result['results'])}"
    )

    for index, passage in enumerate(result["results"], start=1):
        print(
            f"[KB SOURCE {index}] "
            f"Score: {passage['score']} | "
            f"Location: {passage['location']}"
        )

    # return the result
    return result

