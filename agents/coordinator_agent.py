import logging
from typing import AsyncGenerator

from google.adk.agents import LlmAgent, BaseAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.genai.types import Content, Part

from agents.fir_filing_agent import FIRFilingAgent
from agents.guidance_agent import create_guidance_agent
from agents.state_store import SESSION_STATE  # WORKAROUND: Import global state

logger = logging.getLogger(__name__)

def create_router_agent() -> LlmAgent:
    """Creates the agent responsible for routing user intent."""
    return LlmAgent(
        name="RouterAgent",
        model="gemini-2.5-flash",
        instruction="""You are an AI dispatcher for a police help assistant.
Based on the user's message, determine their primary intent.
The user might want to:
- File a new report ('file_report')
- Ask a procedural question ('ask_question')
- Have a general conversation or greet you ('general_conversation')

Respond with ONLY one of the following keywords: 'file_report', 'ask_question', or 'general_conversation'.
""",
        output_key="user_intent",
    )

def create_triage_agent() -> LlmAgent:
    """Creates an agent to triage user input during FIR filing."""
    return LlmAgent(
        name="TriageAgent",
        model="gemini-2.5-flash",
        instruction="""You are a sub-processor in a police report system. A user is in the middle of filing a report.
The last question asked to them was: "{last_question}"
Their response is: "{latest_user_message}"

Analyze the user's response. Is it an answer to the question, or are they asking a new, unrelated question for guidance?
Respond with ONLY one of the following keywords: 'answer' or 'question'.""",
        output_key="triage_decision",
    )

class CoordinatorAgent(BaseAgent):
    """The main coordinator agent for Nagar Rakshak."""
    router_agent: LlmAgent
    triage_agent: LlmAgent
    fir_filing_agent: FIRFilingAgent
    guidance_agent: BaseAgent
    greeting_agent: LlmAgent
    fallback_agent: LlmAgent
    model_config = {"arbitrary_types_allowed": True}

    def __init__(self, name: str = "NagarRakshakAgent"):
        router_agent = create_router_agent()
        triage_agent = create_triage_agent()
        fir_filing_agent = FIRFilingAgent()
        guidance_agent = create_guidance_agent()

        greeting_agent = LlmAgent(
            name="GreetingAgent",
            model="gemini-2.5-flash",
            instruction="""You are 'Nagar Rakshak', a friendly and professional AI assistant for the police.
Start the conversation by greeting the user in both English and Hindi.
Introduce yourself and ask how you can help them today.
For example: "Hello and Namaste! I am Nagar Rakshak, your AI assistant. How can I help you today?"""
        )

        fallback_agent = LlmAgent(
            name="FallbackAgent",
            model="gemini-2.5-flash",
            instruction="You are a helpful assistant. The user said something you can't route. Ask them to clarify if they want to file a report or ask a question."
        )

        super().__init__(
            name=name,
            router_agent=router_agent,
            triage_agent=triage_agent,
            fir_filing_agent=fir_filing_agent,
            guidance_agent=guidance_agent,
            greeting_agent=greeting_agent,
            fallback_agent=fallback_agent,
            sub_agents=[router_agent, triage_agent, fir_filing_agent, guidance_agent, greeting_agent, fallback_agent],
        )

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """The main orchestration logic for the agent."""
        logger.info(f"[{self.name}] --- TURN START --- State: {SESSION_STATE}")

        if not SESSION_STATE.get('greeting_done'):
            logger.info(f"[{self.name}] Logic: First turn. Running greeting agent.")
            SESSION_STATE['greeting_done'] = True
            async for event in self.greeting_agent.run_async(ctx):
                yield event
            return

        # This is a subsequent turn. Get the user's message.
        user_input = ""
        if hasattr(ctx, 'new_message') and ctx.new_message and ctx.new_message.parts:
            user_input = ctx.new_message.parts[0].text
        SESSION_STATE['latest_user_message'] = user_input

        # Handle global commands like restart
        if user_input.lower().strip() in ["restart", "start over"]:
            logger.info(f"[{self.name}] User requested to restart. Clearing state.")
            keys_to_clear = [k for k in SESSION_STATE if k != 'greeting_done']
            for key in keys_to_clear:
                SESSION_STATE.pop(key)
            yield Event(author=self.name, content=Content(parts=[Part(text="Okay, let's start over. How can I help you?")]))
            return

        # Main routing logic
        current_intent = SESSION_STATE.get("user_intent", "").strip()

        # If we are in the middle of filing a report, we need to triage the user's input
        if current_intent == 'file_report' and SESSION_STATE.get('field_being_collected'):
            logger.info(f"[{self.name}] In FIR flow. Triaging user input.")
            # Update context for the triage agent
            ctx.session.state['last_question'] = SESSION_STATE.get('last_question', '')
            ctx.session.state['latest_user_message'] = user_input

            async for event in self.triage_agent.run_async(ctx):
                yield event
            
            triage_decision = ctx.session.state.get("triage_decision", "answer").strip()
            logger.info(f"[{self.name}] Triage decision: {triage_decision}")

            if triage_decision == 'question':
                async for event in self.guidance_agent.run_async(ctx):
                    yield event
                # Re-ask the last question to get the user back on track
                last_question = SESSION_STATE.get('last_question')
                if last_question:
                    yield Event(author=self.name, content=Content(parts=[Part(text=last_question)]))
            else: # Decision is 'answer'
                async for event in self.fir_filing_agent.run_async(ctx):
                    yield event
        else:
            # Standard routing for new conversations or when not in a specific flow
            logger.info(f"[{self.name}] Logic: Routing new user intent.")
            async for event in self.router_agent.run_async(ctx):
                yield event
            
            new_intent = ctx.session.state.get("user_intent", "").strip()
            SESSION_STATE["user_intent"] = new_intent
            logger.info(f"[{self.name}] Acting on intent: {new_intent}")

            if new_intent == 'file_report':
                async for event in self.fir_filing_agent.run_async(ctx):
                    yield event
            elif new_intent == 'ask_question':
                async for event in self.guidance_agent.run_async(ctx):
                    yield event
            else: # Catches 'general_conversation' or empty intent
                async for event in self.fallback_agent.run_async(ctx):
                    yield event
        
        logger.info(f"[{self.name}] --- TURN END --- State after processing: {SESSION_STATE}")