import asyncio
import logging
import uuid
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part

# Import the new conversational agent and its state store
from NagarRakshakConversational.conversational_agent import ConversationalNagarRakshak
from NagarRakshakConversational.state_store import SESSION_STATE

# --- 1. Configure Logging and Constants ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
# Suppress some of the overly verbose logs from underlying libraries
logging.getLogger('google_adk.google.adk.models.google_llm').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

APP_NAME = "NagarRakshakConversationalApp"
USER_ID = "visitor_2" # Using a different user ID to avoid any session conflicts
SESSION_ID = str(uuid.uuid4()) # Generate a unique session ID for each run

async def main():
    """
    Main function to set up and run the new conversational Nagar Rakshak agent.
    """
    print("--- Nagar Rakshak AI Assistant (Conversational Flow) ---")
    print(f"Session ID: {SESSION_ID}")
    print("Type 'exit' to end the conversation.")
    print("-" * 30)