# AI Customer Support Knowledge Base & Agent

An AWS-based agentic AI demonstration for telecommunications customer support, combining retrieval-augmented generation (RAG), tool-based operational workflows, human-in-the-loop approval and execution monitoring.

## Project Overview

Telecommunications customers frequently need assistance with product information, connectivity problems, equipment configuration and unresolved support requests. Relevant information is often distributed across product manuals, FAQs, troubleshooting guides and service policies.

This project demonstrates how an AI assistant can combine enterprise knowledge retrieval with controlled operational actions through a single conversational interface.

The demonstration uses publicly available Telkom documentation and synthetic customer records. It is an independent portfolio project and is not affiliated with Telkom.

## Key Capabilities

- Knowledge retrieval through Amazon Bedrock Knowledge Bases.
- Contextual, multi-turn customer-support conversations.
- Retrieved document source attribution.
- Agent-driven support ticket creation, retrieval and escalation through the Model Context Protocol (MCP).
- Human-in-the-loop confirmation before ticket mutations.
- Deterministic ticket classification validation and support team routing.
- Customer-level ticket ownership validation.
- Expiring, single-use confirmation tokens.
- Bounded model invocation cycles.
- Token consumption, response latency and estimated inference cost monitoring.
- Automated backend testing with pytest.

## Application Demonstration

### Knowledge Retrieval and Source Attribution

The agent retrieves relevant telecommunications documentation from Amazon Bedrock Knowledge Bases and displays the retrieved document sources.

![Knowledge retrieval and source attribution](docs\screenshots\knowledge-retrieval.png)

### Execution Monitoring

The application displays token consumption, response latency, model cycles and estimated inference cost for individual agent invocations.

![AI execution metrics](docs/screenshots/execution-metrics.png)

### Human-in-the-Loop Approval

Ticket creation and escalation require explicit customer confirmation before execution.

![Ticket confirmation workflow](docs/screenshots/ticket-confirmation.png)

### Ticket Lifecycle Management

The agent retrieves and escalates customer-support tickets through MCP tools, with persisted ticket state.

![Ticket escalation workflow](docs/screenshots/ticket-escalation.png)

### Customer Isolation

Backend ownership validation prevents one simulated customer from accessing another customer's ticket.

![Customer isolation demonstration](docs/screenshots/customer-isolation.png)

### Automated Testing

The backend test suite validates ticket routing, ownership, state transitions, duplicate request handling and confirmation authorization.

![Automated pytest results](docs/screenshots/pytest-results.png)

## Architecture

```mermaid
flowchart TD
    U["Customer"] --> UI["Streamlit Interface"]
    UI --> CM["Customer Conversation Manager"]
    CM --> A["Strands Agent"]
    A <--> FM["Amazon Bedrock - Nova Pro"]
    A --> KB["Knowledge Retrieval Tool"]
    KB --> BKB["Bedrock Knowledge Base"]
    BKB --> VS["Amazon S3 Vectors"]
    S3["Amazon S3 - Source Documents"] -.-> BKB

    A --> H["Agent Hooks"]
    H -->|Read operation| MCP["Local MCP Server"]
    H -->|Proposed write operation| P["Pending Ticket Proposal"]
    P --> UI
    UI -->|Explicit customer approval| C["Confirmation Service"]
    C -->|Authorized operation| MCP
    MCP --> TS["Ticket Service"]
    TS --> R["Ticket Repository"]
    R --> D["Local JSON Storage"]

    A --> M["Execution Metrics"]
    M --> UI
```

### Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python 3.12 |
| Foundation model | Amazon Nova Pro via Amazon Bedrock |
| Knowledge retrieval | Amazon Bedrock Knowledge Bases |
| Document storage | Amazon S3 |
| Vector storage | Amazon S3 Vectors |
| Agent orchestration | Strands Agents SDK |
| Operational tool integration | Model Context Protocol (MCP) |
| User interface | Streamlit |
| Demonstration persistence | JSON |
| Automated testing | pytest |
| Configuration | Environment variables and python-dotenv |

## Implementation

### 1. Retrieval-Augmented Generation

The knowledge base contains telecommunications documentation, including:

- Product FAQs
- Troubleshooting guides
- Router manuals
- Terms and conditions
- Customer service policies
- Product catalogues

The agent invokes a dedicated knowledge retrieval tool that calls the Amazon Bedrock Retrieve API.

The retrieval tool returns up to five passages, including document content, retrieval scores and source locations. The agent uses the returned information to formulate customer-support responses.

Retrieved document names are displayed in the interface to improve transparency.

### 2. Agent Orchestration

Strands Agents provides the orchestration layer connecting the foundation model, knowledge retrieval and operational tools.

The agent supports multi-turn conversations through a sliding-window conversation manager.

Custom hooks implement:

- Model invocation limits.
- Token consumption logging.
- Customer reference validation.
- Interception of ticket mutation requests for customer approval.

Each agent invocation is limited to three model calls to constrain execution and reduce uncontrolled inference consumption.

### 3. MCP Operational Tools

The local MCP server exposes three customer-support operations.

| Tool | Purpose |
|---|---|
| `create_support_ticket` | Create and route a new support ticket |
| `get_support_ticket` | Retrieve an existing customer-owned ticket |
| `escalate_support_ticket` | Escalate an unresolved ticket |

Ticket routing is implemented through deterministic business rules rather than relying on the foundation model to select an arbitrary support team.

| Issue category | Assigned team |
|---|---|
| FIBRE_CONNECTIVITY | Fibre Technical Support |
| ROUTER_DEVICE | Device Support |
| ACCOUNT_BILLING | General Customer Support |
| OTHER_UNKNOWN | General Customer Support |

### 4. Human-in-the-Loop Approval

Ticket creation and escalation require explicit customer confirmation.

```mermaid
sequenceDiagram
    participant U as Customer
    participant A as Agent
    participant H as Validation Hook
    participant UI as Application
    participant C as Confirmation Service
    participant M as MCP Server
    participant T as Ticket Service

    U->>A: Request ticket creation or escalation
    A->>H: Request mutation tool
    H-->>A: Intercept execution
    H->>UI: Store pending proposal
    UI->>U: Display Confirm / Cancel

    alt Customer confirms
        U->>UI: Confirm
        UI->>C: Issue action-bound confirmation token
        C-->>UI: Single-use token
        UI->>M: Execute approved operation
        M->>T: Validate and execute
        T->>C: Validate and consume token
        T-->>M: Persisted ticket result
        M-->>UI: Operation result
        UI-->>U: Display confirmed outcome
    else Customer cancels
        U->>UI: Cancel
        UI-->>U: No ticket mutation performed
    end
```

Confirmation tokens are bound to the approved action and its arguments, expire after five minutes and cannot be reused.

The application generates its own request identifier and supplies the active customer reference when executing approved operations.

### 5. Customer Isolation

The interface provides two synthetic customer identities for demonstration purposes.

Agent-level validation checks model-supplied customer references against the active customer context. Backend ticket operations additionally enforce ticket ownership.

A manual demonstration verified that a ticket created by one customer could not be retrieved using the other customer's reference.

Customer selection is simulated identity management, not production authentication.

### 6. Execution Monitoring

The interface exposes execution metrics for agent responses:

- Input tokens
- Output tokens
- Total tokens
- Response latency
- Model cycles
- Estimated model inference cost
- Requested tools, subject to current trace-extraction limitations

Estimated inference cost is calculated using configurable model pricing:

```text
Estimated cost =
    (Input tokens × Input price per million tokens
    + Output tokens × Output price per million tokens)
    / 1,000,000
```

These estimates exclude knowledge retrieval, storage, direct MCP operations and other AWS charges.

## Testing and Validation

### Automated Backend Tests

The automated test suite contains 17 passing tests.

| Test area | Passing tests |
|---|---:|
| Ticket routing rules | 2 |
| Confirmation authorization | 7 |
| Ticket service operations | 8 |
| **Total** | **17** |

Test coverage includes:

- Valid and invalid ticket categories.
- Ticket creation and persistence.
- Ticket retrieval and ownership enforcement.
- Cross-customer retrieval and escalation rejection.
- Ticket state transitions.
- Duplicate request handling.
- Invalid, expired and reused confirmation tokens.
- Confirmation action and argument validation.

Tests use isolated local storage or mocked dependencies where appropriate. They do not require live Bedrock inference.

### Manual End-to-End Validation

| Scenario | Result |
|---|---|
| Product information retrieval | Passed |
| Contextual product follow-up | Passed |
| Retrieved document attribution | Passed |
| Ticket creation proposal | Passed |
| Customer-approved ticket creation | Passed |
| Ticket retrieval using explicit ID | Passed |
| Customer-approved escalation | Passed |
| Retrieval of escalated ticket | Passed |
| Cross-customer ticket retrieval rejection | Passed |
| Knowledge retrieval failure handling | Passed |
| Token and estimated cost monitoring | Passed |
| Implicit references to recently created tickets | Known limitation |

### Observed Execution Metrics

The following results were captured during individual development and demonstration runs.

| Scenario | Input tokens | Output tokens | Total tokens |
|---|---:|---:|---:|
| Product information retrieval | 5,015 | 272 | 5,287 |
| Contextual payment-method follow-up | 9,625 | 152 | 9,777 |
| Ticket creation proposal | 3,163 | 199 | 3,362 |
| Ticket retrieval | 4,739 | 193 | 4,932 |
| Ticket escalation proposal | 4,988 | 235 | 5,223 |
| Escalated ticket retrieval | 5,196 | 208 | 5,404 |

Example observed response latencies:

| Scenario | Response latency |
|---|---:|
| Product information retrieval | 6.79 seconds |
| Contextual payment-method follow-up | 3.18 seconds |
| Explicit ticket retrieval | 2.53 seconds |

These are individual observations, not statistical performance benchmarks or comprehensive answer-quality evaluation results.

## Repository Structure

```text
.
├── app.py
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── data/
│   └── customers.json
├── src/
│   ├── agent.py
│   ├── config.py
│   ├── confirmation_repository.py
│   ├── confirmation_service.py
│   ├── conversation_manager.py
│   ├── kb_retrieval.py
│   ├── mcp_server.py
│   ├── ticket_repository.py
│   ├── ticket_rules.py
│   ├── ticket_schema.py
│   └── ticket_service.py
└── tests/
    ├── test_confirmation_service.py
    ├── test_ticket_rules.py
    └── test_ticket_service.py
```

Runtime ticket and confirmation records are generated locally and excluded from version control.

## Getting Started

### Prerequisites

- Python 3.12
- AWS account with configured credentials
- Access to the configured Amazon Bedrock foundation model
- An existing Amazon Bedrock Knowledge Base with ingested support documentation
- IAM permissions for Bedrock model inference and knowledge base retrieval

AWS infrastructure must be provisioned separately. This repository contains the application layer and does not automatically deploy the AWS knowledge base or vector storage infrastructure.

### 1. Create a Virtual Environment

```powershell
# Create and activate the Python virtual environment.
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install the project dependencies.
python -m pip install -r requirements.txt
```

### 2. Configure Environment Variables

```powershell
# Create a local configuration file from the public template.
Copy-Item .env.example .env
```

Update the local `.env` file with the appropriate AWS configuration.

| Variable | Purpose |
|---|---|
| `AWS_PROFILE` | Optional local AWS credential profile |
| `AWS_REGION` | AWS deployment region |
| `BEDROCK_MODEL_ID` | Foundation model identifier |
| `BEDROCK_KB_ID` | Existing Bedrock Knowledge Base identifier |
| `BEDROCK_INPUT_PRICE_PER_MILLION` | Optional input token pricing in USD |
| `BEDROCK_OUTPUT_PRICE_PER_MILLION` | Optional output token pricing in USD |

AWS credentials should be configured through the standard AWS credential provider chain rather than embedded in application code.

### 3. Run the Application

```powershell
# Start the Streamlit customer-support demonstration.
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser.

The application starts the local MCP server automatically.

### 4. Run Automated Tests

```powershell
# Execute the automated backend test suite.
python -m pytest tests/ -v
```

## Example Demonstration Workflow

1. Select synthetic customer `CUST-001`.
2. Ask: "What is Telkom Prepaid Compact Fibre?"
3. Ask: "Do I need to purchase a separate router?"
4. Request: "My fibre connection keeps disconnecting. Please create a support ticket."
5. Confirm the proposed ticket creation.
6. Copy the generated ticket ID.
7. Request the current status using the explicit ticket ID.
8. Request escalation of that ticket and confirm the proposal.
9. Retrieve the ticket again to verify its ESCALATED status.
10. Switch to `CUST-002` and attempt to retrieve the same ticket to demonstrate ownership enforcement.

## Architectural Trade-offs and Known Limitations

This project prioritizes a working, observable demonstration over production-scale infrastructure.

- **Conversation state:** Confirmed ticket operations occur outside the agent's normal execution loop. Synchronization of confirmed application state with agent history is incomplete. Explicit ticket identifiers should be used for retrieval and escalation.
- **Persistence:** Local JSON storage simplifies demonstration setup but is not designed for concurrent production workloads.
- **Identity:** Customer selection simulates identity and does not implement authentication.
- **Observability:** Token and latency monitoring are operational. Tool and source extraction require further validation across longer conversations.
- **Retrieval quality:** Retrieved sources are exposed, but their presence does not guarantee that every generated claim is grounded.
- **Testing:** Automated backend tests and manual end-to-end scenarios are implemented. Comprehensive automated MCP integration testing and systematic agent evaluation remain future work.
- **Operational integration:** Ticket escalation changes a simulated ticket record. No real telecommunications support system is connected.

## Future Improvements

- Structured synchronization of authoritative application state with agent context.
- Separate proposal tools from authorized execution operations.
- Production authentication and authorization.
- Transactional persistence and concurrency controls.
- Automated integration testing and repeatable agent evaluation.
- More robust tool execution tracing and source attribution.
- Infrastructure as code and deployment automation.

## Disclaimer

This application is an independent technical portfolio demonstration. It uses synthetic customer records and publicly available telecommunications documentation. It is not an official Telkom product or customer-support service.