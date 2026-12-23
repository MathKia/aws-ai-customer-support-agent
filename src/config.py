"""Central configuration for the customer-support demonstration."""

import os
from pathlib import Path
from dotenv import load_dotenv

# Locate the project root independently of the working directory.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Load local configuration without overriding existing environment variables.
load_dotenv(PROJECT_ROOT / ".env")

# AWS configuration.
# None allows boto3 to use its default credential provider chain.
AWS_PROFILE = os.getenv("AWS_PROFILE") or None
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Bedrock configuration.
BEDROCK_MODEL_ID = os.getenv(
    "BEDROCK_MODEL_ID",
    "amazon.nova-pro-v1:0",
)

KNOWLEDGE_BASE_ID = os.getenv("BEDROCK_KB_ID")

# Optional model pricing in USD per million tokens.
INPUT_PRICE_PER_MILLION = (
    os.getenv("BEDROCK_INPUT_PRICE_PER_MILLION") or None
)

OUTPUT_PRICE_PER_MILLION = (
    os.getenv("BEDROCK_OUTPUT_PRICE_PER_MILLION") or None
)