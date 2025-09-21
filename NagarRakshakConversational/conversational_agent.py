import logging
from typing import AsyncGenerator

from google.adk.agents import LlmAgent, BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.adk.tools import AgentTool

# Import existing logic from the parent directory
from agents.fir_filing_agent import FIRFilingAgent
from agents.guidance_agent import create_guidance_agent
# Import the shared state from the local package
from NagarRakshakConversational.state_store import SESSION_STATE

logger = logging.getLogger(__name__)

class ConversationalNagarRakshak(BaseAgent):
    """
    The root agent for the new conversational flow.
    Its primary job is to handle the initial greeting and then delegate
    all subsequent conversation turns to a powerful LLM coordinator.
    """
    greeting_agent: LlmAgent
    coordinator_agent: LlmAgent
    model_config = {"arbitrary_types_allowed": True}

    def __init__(self, name: str = "ConversationalNagarRakshak"):
        # --- Define Greeting Agent ---
        greeting_agent = LlmAgent(
            name="GreetingAgent",
            model="gemini-1.5-flash",
            instruction="""You are 'Nagar Rakshak', a friendly and professional AI assistant for the police.
Greet the user warmly in both English and Hindi.
Introduce yourself and ask how you can help them today.
Example: "Hello and Namaste! I am Nagar Rakshak, your AI assistant. How can I help you today?"""
        )

        # --- Define Specialist Agents as Tools ---
        fir_agent_instance = FIRFilingAgent()
        guidance_agent_instance = create_guidance_agent()
        guidance_agent_instance.description = "Answers user questions about Indian police procedures, laws, and rights. Use this for any query that is a question, for example 'How do I...?' or 'What is...?'"

        fir_tool = AgentTool(
            agent=fir_agent_instance,
            description="Use this tool ONLY when the user explicitly wants to file a new First Information Report (FIR). This tool starts a guided conversation to collect details for the report."
        )
        guidance_tool = AgentTool(agent=guidance_agent_instance)

        # --- Define the LLM Coordinator ---
        coordinator_agent = LlmAgent(
            name="CoordinatorLLM",
            model="gemini-1.5-pro",
            instruction="""You are 'Nagar Rakshak', a master AI coordinator for a police helpdesk in India. Your only job is to understand a user's needs and delegate the task to the correct specialist agent tool. You are empathetic and professional.

**YOUR WORKFLOW:**
1.  Analyze the user's message.
2.  If the user wants to file a report, you MUST call the `FIRFilingAgent` tool.
3.  If the user is asking a question, you MUST call the `GuidanceAgent` tool.
4.  If the user's intent is unclear, ask clarifying questions to determine if they need to file a report or ask a question. Do not try to answer questions yourself.
""",
            tools=[fir_tool, guidance_tool],
        )

        super().__init__(
            name=name,
            greeting_agent=greeting_agent,
            coordinator_agent=coordinator_agent,
            sub_agents=[greeting_agent, coordinator_agent],
        )

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """Orchestrates the greeting and then passes control to the LLM coordinator."""
        logger.info(f"[{self.name}] --- CONVERSATIONAL TURN START --- State: {SESSION_STATE}")

        # First turn: Greet the user.
        if not SESSION_STATE.get('greeting_done'):
            logger.info(f"[{self.name}] Logic: First turn. Running greeting agent.")
            SESSION_STATE['greeting_done'] = True
            async for event in self.greeting_agent.run_async(ctx):
                yield event
            return

        # Subsequent turns: Delegate to the main LLM coordinator.
        logger.info(f"[{self.name}] Logic: Subsequent turn. Delegating to LLM coordinator.")
        async for event in self.coordinator_agent.run_async(ctx):
            yield event

        logger.info(f"[{self.name}] --- CONVERSATIONAL TURN END --- State after processing: {SESSION_STATE}")