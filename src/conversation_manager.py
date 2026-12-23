from src.agent import create_agent


class CustomerConversation:
    def __init__(self, mcp_tools, customer_ref):
        self.mcp_tools = mcp_tools
        self.proposal_store = {"pending": None}
        self.create_customer_session(customer_ref)

    # creates fresh agent for new customer, preventing history carryover
    def create_customer_session(self, customer_ref):
        self.customer_ref = customer_ref
        self.agent = create_agent(self.mcp_tools, customer_ref, self.proposal_store)

    # reuses the same agent, preserving conversation history
    def send(self, message):
        return self.agent(message)

    # creates fresh agent for current customer, clearing convo history 
    def reset(self):
        self.proposal_store["pending"] = None
        self.create_customer_session(self.customer_ref)