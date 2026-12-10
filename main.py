"""Run the Painter + Critic loop once and log the full conversation.

Usage: python main.py
"""
import asyncio
import glob
import os
import sys

from dotenv import load_dotenv

load_dotenv()
missing = [v for v in ("LEHMUS_API_KEY", "MODEL") if not os.environ.get(v)]
if missing:
    sys.exit(f"Missing required environment variable(s): {', '.join(missing)}. "
             "Copy .env.example to .env and fill them in.")

from google.adk.agents.run_config import RunConfig  # noqa: E402
from google.adk.runners import Runner  # noqa: E402
from google.adk.sessions import InMemorySessionService  # noqa: E402
from google.genai import types  # noqa: E402

import agents  # noqa: E402  (reads env vars at import, so must come after load_dotenv)

APP, USER = "painter_critic", "student"
LOG_PATH = os.path.join(agents.OUTPUT_DIR, "conversation_log.txt")


def format_event(event, round_no: int) -> list[str]:
    lines = []
    for part in (event.content.parts if event.content else None) or []:
        tag = f"[round {round_no}] {event.author}"
        if part.function_call:
            lines.append(f"{tag} -> {part.function_call.name}({dict(part.function_call.args or {})})")
        elif part.function_response:
            lines.append(f"{tag} <- {part.function_response.name}: {part.function_response.response}")
        elif part.text and not part.thought:
            lines.append(f"{tag}: {part.text.strip()}")
    return lines


async def main() -> None:
    os.makedirs(agents.OUTPUT_DIR, exist_ok=True)
    # Old round files from a longer previous run would mix into this run's progression.
    for old in glob.glob(os.path.join(agents.OUTPUT_DIR, "round_*.png")):
        os.remove(old)

    session_service = InMemorySessionService()
    session = await session_service.create_session(app_name=APP, user_id=USER)
    runner = Runner(app_name=APP, agent=agents.root_agent, session_service=session_service)
    start = types.Content(role="user", parts=[types.Part(text=f"Please draw: {agents.SUBJECT}")])

    round_no, last_author = 0, None
    with open(LOG_PATH, "w", encoding="utf-8") as log:
        header = f"SUBJECT: {agents.SUBJECT}\n"
        print(header)
        log.write(header + "\n")
        # A single framework call: the LoopAgent drives all rounds.
        async for event in runner.run_async(
            user_id=USER,
            session_id=session.id,
            new_message=start,
            run_config=RunConfig(max_llm_calls=1000),
        ):
            if event.author == "painter" and last_author != "painter":
                round_no += 1
            last_author = event.author
            for line in format_event(event, round_no):
                print(line, flush=True)
                log.write(line + "\n")
                log.flush()

    print(f"\nDone after {round_no} round(s). Images and log are in '{agents.OUTPUT_DIR}/'.")


if __name__ == "__main__":
    asyncio.run(main())
