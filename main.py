"""Programmatic example: run the hello_agent without the adk CLI.

Usage: uv run python main.py
"""
import asyncio

from dotenv import load_dotenv
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from hello_agent.agent import root_agent

load_dotenv()

APP_NAME = "hello_agent_demo"
USER_ID = "demo-user"
SESSION_ID = "demo-session"


async def ask(runner: Runner, text: str) -> None:
    print(f"\n>>> {text}")
    message = types.Content(role="user", parts=[types.Part(text=text)])
    async for event in runner.run_async(
        user_id=USER_ID, session_id=SESSION_ID, new_message=message
    ):
        if event.is_final_response() and event.content and event.content.parts:
            print(f"<<< {event.content.parts[0].text}")


async def main() -> None:
    session_service = InMemorySessionService()
    await session_service.create_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=SESSION_ID
    )
    runner = Runner(
        agent=root_agent, app_name=APP_NAME, session_service=session_service
    )
    await ask(runner, "Hi! What's the weather in Tokyo?")
    await ask(runner, "And San Francisco?")


if __name__ == "__main__":
    asyncio.run(main())
