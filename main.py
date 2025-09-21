import asyncio
import logging
import uuid
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai.types import Content, Part
from agents.coordinator_agent import CoordinatorAgent

# --- 1. Configure Logging and Constants ---
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__) 

APP_NAME = "NagarRakshakApp"
USER_ID = "visitor_1"
SESSION_ID = str(uuid.uuid4()) # Generate a unique session ID for each run

async def main():
    """
    Main function to set up and run the Nagar Rakshak agent.
    """
    print("--- Nagar Rakshak AI Assistant ---")
    print(f"Session ID: {SESSION_ID}")
    print("Type 'exit' to end the conversation.")
    print("-" * 30)

    # --- 2. Initialize Agent and ADK Runner ---
    try:
        coordinator_agent = CoordinatorAgent()
        session_service = InMemorySessionService()
        runner = Runner(
            agent=coordinator_agent,
            app_name=APP_NAME,
            session_service=session_service
        )
    except Exception as e:
        logger.error(f"Failed to initialize agent or runner: {e}", exc_info=True)
        print("\nError: Failed to initialize the agent. Please check the logs.")
        return

    # --- 3. Create a new session for the conversation ---
    await session_service.create_session(
        app_name=APP_NAME,
        user_id=USER_ID,
        session_id=SESSION_ID,
        state={}
    )

    # --- 4. Get the initial greeting from the agent ---
    print("Nagar Rakshak: ", end="", flush=True)
    # The first run has no user message, which triggers the greeting logic.
    async for event in runner.run_async(
        user_id=USER_ID, session_id=SESSION_ID, new_message=None
    ):
        if event.is_final_response() and event.content and event.content.parts:
            print(event.content.parts[0].text, end="")
    print() # For the newline after the greeting

    # --- 5. Start Interactive Chat Loop for all subsequent turns ---
    loop = asyncio.get_running_loop()
    while True:
        try:
            user_input = await loop.run_in_executor(None, lambda: input("You: "))

            if user_input.lower() == 'exit':
                print("Thank you for using Nagar Rakshak. Goodbye!")
                break

            message = Content(role='user', parts=[Part(text=user_input)])
            
            final_response = ""
            async for event in runner.run_async(
                user_id=USER_ID,
                session_id=SESSION_ID,
                new_message=message
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    response_text = event.content.parts[0].text
                    print(f"Nagar Rakshak: {response_text}")
                    final_response += response_text + "\n"
            
            if not final_response:
                print("Nagar Rakshak: I'm sorry, I encountered an issue and cannot respond right now.")

        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except Exception as e:
            logger.error(f"An error occurred during the conversation: {e}", exc_info=True)
            print("An unexpected error occurred. Please try again.")


if __name__ == "__main__":
    try:
        print("Initializing agent... Please wait.")
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nApplication terminated by user.")