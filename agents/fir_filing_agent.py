import logging
from typing import AsyncGenerator
import json

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.genai.types import Content, Part
from pydantic import ValidationError

from agents.schemas import FIRSchema
from tools.database_tools import save_fir
from agents.state_store import SESSION_STATE

# Configure logging
logger = logging.getLogger(__name__)

# Define the fields to be collected conversationally, in order.
CONVERSATIONAL_FIELDS = {
    "victim_full_name": "First, could you please tell me your full name?",
    "contact_phone": "Thank you. What is a 10-digit mobile number we can use to contact you?",
    "incident_type": "What was the nature of the incident? (e.g., theft, assault, cybercrime)",
    "incident_datetime": "When did the incident occur? Please provide the date and approximate time.",
    "incident_location_address": "Where did the incident take place? Please provide an address or the nearest landmark.",
    "incident_description": "Please describe the incident in as much detail as you can. The more details, the better.",
    "suspect_names": "Do you have any information about the suspect(s)? If so, please provide their name(s). If not, just say no.",
    "witness_names_contacts": "Were there any witnesses? If so, could you provide their names or contact information?",
    "property_details": "Was any property stolen or involved? If yes, please provide details (e.g., phone model and IMEI, vehicle registration number).",
    "contact_email": "Finally, would you like to add an email address to the report? If not, just say no.",
}

def create_extractor_agent() -> LlmAgent:
    """Creates an agent whose sole job is to extract an answer from user text."""
    return LlmAgent(
        name="ExtractorAgent",
<<<<<<< HEAD
        model="gemini-1.5-flash",
=======
        model="gemini-2.5-flash",
>>>>>>> dfc6f9a (Initial commit of Nagar Rakshak Agent)
        instruction="""You are a data extraction component. Your job is to extract the user's answer to a specific question from their message.
        The question you were waiting for an answer to is in the session state key 'last_question'.
        The user's full message is provided as input.
        Extract the answer precisely. For example, if the user says 'My name is John Doe', the answer is 'John Doe'. If they just say 'John Doe', the answer is 'John Doe'.
        Output ONLY the extracted answer and nothing else.""",
        output_key="extracted_answer",
    )

def create_summarizer_agent() -> LlmAgent:
    """Creates an agent to refine conversational answers into official statements."""
    return LlmAgent(
        name="SummarizerAgent",
<<<<<<< HEAD
        model="gemini-1.5-flash",
        instruction="""You are a police report assistant. You will be given a JSON object of conversational answers from a user.
        Your task is to review all fields and rewrite them to be concise, formal, and suitable for an official police document.
        - Correct grammar and spelling.
        - Remove conversational filler (e.g., 'I think it was...', 'maybe around...').
        - Standardize date/time formats where possible (e.g., 'yesterday at 10pm' -> '2025-09-20 22:00:00').
        - Ensure the language is objective and factual.
        - For example, if 'incident_description' is 'some goon forcefully took my tesla model y', a good output would be 'The victim's vehicle, a Tesla Model Y, was forcefully taken by an assailant.'
        The input JSON is in the session state key `raw_fir_data`.
        You MUST return a valid JSON object with the exact same keys as the input, but with the refined values.""",
=======
        model="gemini-2.5-flash",
        instruction="""You are a JSON transformation service. Your only function is to refine the values within a JSON object according to police standards and return a valid JSON object.
        The input JSON is in the session state key `raw_fir_data`.

        **RULES:**
        1.  Your output MUST be a single, valid JSON object.
        2.  Do NOT add any text, explanation, or markdown formatting like ```json before or after the JSON object.
        3.  The output JSON object MUST use these exact keys: "victim_full_name", "contact_phone", "incident_type", "incident_datetime", "incident_location_address", "incident_description", "suspect_names", "witness_names_contacts", "property_details", "contact_email".

        Refine the values to be formal and objective. Convert dates and times to a standard format (e.g., YYYY-MM-DD HH:MM:SS). Return ONLY the JSON object.""",
>>>>>>> dfc6f9a (Initial commit of Nagar Rakshak Agent)
        output_key="refined_fir_data",
    )

class FIRFilingAgent(BaseAgent):
    """
    A custom agent to manage the conversational FIR filing workflow using a state machine.
    """
    extractor_agent: LlmAgent
    summarizer_agent: LlmAgent
    model_config = {"arbitrary_types_allowed": True}

    def __init__(self, name: str = "FIRFilingAgent"):
        extractor_agent = create_extractor_agent()
        summarizer_agent = create_summarizer_agent()
        super().__init__(name=name, extractor_agent=extractor_agent, summarizer_agent=summarizer_agent, sub_agents=[extractor_agent, summarizer_agent])

    async def _run_async_impl(self, ctx: InvocationContext) -> AsyncGenerator[Event, None]:
        """Orchestrates the conversation using a state machine logic."""
        logger.info(f"[{self.name}] Running FIR filing turn. State: {SESSION_STATE}")

        # STATE 1: We were waiting for an answer. Time to extract it.
        field_being_collected = SESSION_STATE.get('field_being_collected')
        if field_being_collected:
            logger.info(f"[{self.name}] User has responded. Running ExtractorAgent to find answer for '{field_being_collected}'.")
            async for event in self.extractor_agent.run_async(ctx):
                yield event
            
            if ctx.session.state.get('extracted_answer'):
                SESSION_STATE['extracted_answer'] = ctx.session.state.get('extracted_answer')

            answer = SESSION_STATE.get('extracted_answer')
            if answer:
                logger.info(f"[{self.name}] Extracted answer for '{field_being_collected}': '{answer}'")
                SESSION_STATE[field_being_collected] = answer.strip()
            
            SESSION_STATE.pop('field_being_collected', None)
            SESSION_STATE.pop('last_question', None)
            SESSION_STATE.pop('extracted_answer', None)

        # STATE 2: Find the next field to ask for.
        next_field_to_ask = None
        for field in CONVERSATIONAL_FIELDS:
            if field not in SESSION_STATE:
                next_field_to_ask = field
                break
        
        if next_field_to_ask:
            question = CONVERSATIONAL_FIELDS[next_field_to_ask]
            logger.info(f"[{self.name}] Asking for '{next_field_to_ask}': '{question}'")
            SESSION_STATE['field_being_collected'] = next_field_to_ask
            SESSION_STATE['last_question'] = question
            yield Event(author=self.name, content=Content(parts=[Part(text=question)]))
            return

        # STATE 3: All fields are collected. Summarize, validate, and finalize.
        logger.info(f"[{self.name}] All information collected. Summarizing for official record.")
        raw_fir_data = {key: SESSION_STATE.get(key) for key in CONVERSATIONAL_FIELDS.keys()}
        SESSION_STATE['raw_fir_data'] = json.dumps(raw_fir_data)

        async for event in self.summarizer_agent.run_async(ctx):
            yield event

        if ctx.session.state.get('refined_fir_data'):
            SESSION_STATE['refined_fir_data'] = ctx.session.state.get('refined_fir_data')

        refined_data_str = SESSION_STATE.get('refined_fir_data', json.dumps(raw_fir_data))
<<<<<<< HEAD
        try:
            refined_data = json.loads(refined_data_str)
        except json.JSONDecodeError:
            logger.error("SummarizerAgent produced invalid JSON. Falling back to raw data.")
=======
        # Attempt to clean the JSON string if it's wrapped in markdown
        if refined_data_str.strip().startswith("```json"):
            logger.info("SummarizerAgent output contains markdown. Stripping it.")
            refined_data_str = refined_data_str.strip()[7:-3].strip()
        try:
            refined_data = json.loads(refined_data_str)
        except json.JSONDecodeError:
            logger.error("SummarizerAgent produced invalid JSON after cleaning. Falling back to raw data.")
>>>>>>> dfc6f9a (Initial commit of Nagar Rakshak Agent)
            refined_data = raw_fir_data

        logger.info(f"[{self.name}] Refined FIR data: {refined_data}")

        try:
            validated_data = FIRSchema(**refined_data).model_dump()
            logger.info(f"[{self.name}] FIR data validated successfully.")
        except ValidationError as e:
            first_error = e.errors()[0]
            field_with_error = str(first_error['loc'][0])
            error_message = first_error['msg']
            logger.error(f"[{self.name}] Validation error on field '{field_with_error}': {error_message}")
            SESSION_STATE.pop(field_with_error, None)
            question_for_field = CONVERSATIONAL_FIELDS.get(field_with_error, "the information")
            response_text = f"It seems there was an issue with the {field_with_error.replace('_', ' ')} you provided: \"{error_message}\". Let's try that again. {question_for_field}"
            SESSION_STATE['field_being_collected'] = field_with_error
            SESSION_STATE['last_question'] = question_for_field
            yield Event(author=self.name, content=Content(parts=[Part(text=response_text)]))
            return

        final_fir_record = save_fir(validated_data)
        fir_number = final_fir_record['fir_number']
        logger.info(f"[{self.name}] FIR saved with number: {fir_number}")

<<<<<<< HEAD
        response_text = f"Thank you. Your report has been filed. Your FIR Number is {fir_number}. Would you like a PDF copy of this report? (yes/no)"
        yield Event(author=self.name, content=Content(parts=[Part(text=response_text)]))
        
        SESSION_STATE['final_fir_record'] = final_fir_record
=======
        response_text = f"Thank you. Your report has been filed successfully. Your FIR Number is {fir_number}. Is there anything else I can help you with?"
        yield Event(author=self.name, content=Content(parts=[Part(text=response_text)]))
        
        # Clean up the state to allow for a new conversation flow
        keys_to_clear = [k for k in SESSION_STATE if k != 'greeting_done']
        for key in keys_to_clear:
            SESSION_STATE.pop(key)

>>>>>>> dfc6f9a (Initial commit of Nagar Rakshak Agent)
        logger.info(f"[{self.name}] FIR filing process complete.")