# imports
import boto3
from botocore.exceptions import BotoCoreError, ClientError
from strands import tool

# CONSTANTS
AWS_PROFILE = "iamadmin-general"
AWS_REGION = "us-east-1"
KB_ID = "BPAEOQJGA2"

# connect to AWS via boto
session = boto3.Session(
    profile_name=AWS_PROFILE,
    region_name=AWS_REGION,
)

# create bedrock agent runtime client
client = session.client("bedrock-agent-runtime")

# retrieve knowledge tool function to query KB
def retrieve_knowledge(query: str) -> dict:
    if not query.strip():
        return {
            "status": "no_results",
            "results": [],
            "message": "The retrieval query is empty.",
        }

    try:
        response = client.retrieve(
            knowledgeBaseId=KB_ID,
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
    return retrieve_knowledge(query)

    print(
        f"[TOOL] Status: {result['status']} | "
        f"Passages: {len(result['results'])}"
    )


if __name__ == "__main__":
    result = retrieve_knowledge("   ")
    print(result)
