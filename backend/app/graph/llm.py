import os                                         # read environment variables
import re                                         # regex, to find JSON inside text
import json                                       # turn a JSON string into a Python dict
from functools import lru_cache                   # remembers a function's result
from dotenv import load_dotenv                    # loads .env
from langchain_openai import ChatOpenAI           # works with Gemini via base_url

load_dotenv()                                     # put LLM_API_KEY etc. into os.environ


@lru_cache                                        # first call creates the client; later calls reuse it
def get_llm() -> ChatOpenAI:
    return ChatOpenAI(
        model=os.getenv("LLM_MODEL"),             # e.g. gemini-2.5-flash
        api_key=os.getenv("LLM_API_KEY"),         # your Gemini key
        base_url=os.getenv("LLM_BASE_URL"),       # Gemini's OpenAI-compatible address
        temperature=0,                            # consistent, less random answers
        max_retries=3,                            # auto-retry on temporary errors (e.g. rate limits)
        timeout=60,                               # give up on a single call after 60 seconds
    )


def ask_llm(system: str, user: str) -> str:
    """Send a system + user message, return the reply text."""
    messages = [
        ("system", system),                       # the role/rules for the LLM
        ("human", user),                          # the actual question + data
    ]
    response = get_llm().invoke(messages)         # call the model
    return response.content                       # just the text


def ask_json(system: str, user: str, fallback: dict) -> dict:
    """Ask the LLM for JSON. If the reply can't be parsed, return `fallback`."""
    text = ask_llm(system, user)                  # raw reply, may include ```json fences or extra words
    match = re.search(r"\{.*\}", text, re.DOTALL) # grab from the first { to the last } (DOTALL = across lines)
    if not match:                                 # no JSON at all
        return fallback
    try:
        data = json.loads(match.group())          # parse the JSON text into a dict
    except json.JSONDecodeError:                  # broken JSON (missing quote, trailing comma...)
        return fallback
    return data if isinstance(data, dict) else fallback  # we only accept a JSON object