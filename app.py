import asyncio
import uuid
import logging
from flask import Flask, request, jsonify, render_template
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from agents.coordinator_agent import CoordinatorAgent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part

# --- App and Logging Setup ---
app = Flask(__name__, template_folder='frontend', static_folder='frontend')
logging.basicConfig(level=logging.INFO)
# Suppress some of the overly verbose logs from underlying libraries
logging.getLogger('google_adk.google.adk.models.google_llm').setLevel(logging.WARNING)
logging.getLogger('httpx').setLevel(logging.WARNING)


# --- ADK Agent Setup ---
# This setup happens only once when the app starts.
APP_NAME = "NagarRakshakWebApp"
USER_ID = "webapp_user" # A single user ID for this simple frontend

coordinator_agent = CoordinatorAgent()
session_service = InMemorySessionService()
runner = Runner(
    agent=coordinator_agent,
    app_name=APP_NAME,
    session_service=session_service
)

# --- Async Handling ---
# This is a helper to run our async ADK code from a sync Flask route
def run_async(coro):
    # A better implementation would use a single running event loop
    # but for this simple test app, this is sufficient.
    return asyncio.run(coro)

async def get_agent_response(session_id: str, user_message_text: str | None):
    """Gets a response from the ADK agent for a given session and message."""
    # Create a new session if it doesn't exist
    if not await session_service.get_session(APP_NAME, USER_ID, session_id):
        await session_service.create_session(
            app_name=APP_NAME,
            user_id=USER_ID,
            session_id=session_id,
            state={}
        )

    message = Content(role='user', parts=[Part(text=user_message_text)]) if user_message_text else None
    
    final_response = ""
    try:
        async for event in runner.run_async(
            user_id=USER_ID,
            session_id=session_id,
            new_message=message
        ):
            if event.is_final_response() and event.content and event.content.parts:
                final_response += event.content.parts[0].text + "\n"
    except Exception as e:
        logging.error(f"Error during agent run: {e}", exc_info=True)
        return "I'm sorry, I encountered an internal error. Please try again."
    
    return final_response.strip()

# --- Flask Routes ---
@app.route('/')
def index():
    """Serves the main HTML page."""
    return render_template('index.html')

@app.route('/start', methods=['POST'])
def start_conversation():
    """Starts a new session and gets the initial greeting."""
    session_id = str(uuid.uuid4())
    # Get the initial greeting by sending no message
    greeting = run_async(get_agent_response(session_id, None))
    return jsonify({'session_id': session_id, 'response': greeting})

@app.route('/chat', methods=['POST'])
def chat():
    """Handles a user message in an existing session."""
    data = request.json
    user_message = data.get('message')
    session_id = data.get('session_id')

    if not session_id or not user_message:
        return jsonify({'error': 'session_id and message are required'}), 400
    
    bot_response = run_async(get_agent_response(session_id, user_message))
    
    return jsonify({'response': bot_response})

if __name__ == '__main__':
    # Note: `debug=True` is for development. In production, use a proper WSGI server.
    app.run(host='0.0.0.0', port=5001, debug=True)
