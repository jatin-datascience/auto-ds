import os                                         # read environment variables
import re                                         # regex, to find JSON inside text
import json                                       # turn a JSON string into a Python dict
import hashlib                                    # make a short fingerprint of a prompt (cache key)
import uuid
from datetime import datetime, timezone
from functools import lru_cache                   # remembers a function's result
from pathlib import Path
from dotenv import load_dotenv                    # loads .env
from langchain_openai import ChatOpenAI           # works with Gemini via base_url

load_dotenv()                                     # put LLM_API_KEY etc. into os.environ

# ---------------------------------------------------------------- response cache
# Same prompt in -> same answer out (temperature=0), so we save every answer on disk.
# Next time the exact same prompt comes, we read the file instead of calling Gemini:
# 0 tokens, 0 cost, instant. Turn it off with LLM_CACHE=off in .env.
CACHE_DIR = Path(os.getenv("LLM_CACHE_DIR", "data/llm_cache"))
CACHE_ON = os.getenv("LLM_CACHE", "on").lower() != "off"


@lru_cache                                        # first call creates the client; later calls reuse it
def get_llm() -> ChatOpenAI:
    extra = {}
    # Gemini 2.5 "thinks" before answering, and thinking tokens count against the free quota.
    # LLM_REASONING_EFFORT=none in .env turns thinking off (our tasks are simple: pick from lists, write 2 lines).
    if os.getenv("LLM_REASONING_EFFORT"):
        extra["reasoning_effort"] = os.getenv("LLM_REASONING_EFFORT")
    return ChatOpenAI(
        model=os.getenv("LLM_MODEL"),             # e.g. gemini-3.5-flash-lite
        api_key=os.getenv("LLM_API_KEY"),         # your Gemini key
        base_url=os.getenv("LLM_BASE_URL"),       # Gemini's OpenAI-compatible address
        temperature=0,                            # consistent, less random answers
        max_retries=3,                            # auto-retry on temporary errors (e.g. free-tier rate limits)
        timeout=60,                               # give up on a single call after 60 seconds
        **extra,
    )


def _cache_path(system: str, user: str) -> Path:
    """Fingerprint = SHA-256 of model + prompts. Any change in the prompt -> a new key."""
    text = f"{os.getenv('LLM_MODEL')}\n---\n{system}\n---\n{user}"
    key = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"{key}.json"


def ask_llm_cached(system: str, user: str, cache_if=None) -> tuple[str, bool]:
    """Like ask_llm, but also tells you if the answer came from the cache: (text, cache_hit).
    cache_if(text) -> bool lets the caller refuse to cache a bad answer (e.g. broken JSON)."""
    path = _cache_path(system, user)
    if CACHE_ON and path.exists():                # cache HIT: no API call at all
        return json.loads(path.read_text(encoding="utf-8"))["reply"], True

    messages = [
        ("system", system),                       # the role/rules for the LLM
        ("human", user),                          # the actual question + data
    ]
    reply = get_llm().invoke(messages).content    # cache MISS: call the model

    if CACHE_ON and (cache_if is None or cache_if(reply)):    # only good answers are saved
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(f".{uuid.uuid4().hex}.tmp")   # unique temp file per writer, then rename:
            tmp.write_text(json.dumps({                # a crash mid-write never leaves a broken cache file
                "model": os.getenv("LLM_MODEL"),
                "created": datetime.now(timezone.utc).isoformat(),
                "reply": reply,
            }), encoding="utf-8")
            tmp.replace(path)
        except OSError:                               # cache is a bonus: never fail the request over it
            pass
    return reply, False


def ask_llm(system: str, user: str) -> str:
    """Send a system + user message, return the reply text (cached)."""
    return ask_llm_cached(system, user)[0]


def parse_json(text: str, fallback):
    """Pull the {...} object out of an LLM reply. Return `fallback` if impossible."""
    match = re.search(r"\{.*\}", text, re.DOTALL) # grab from the first { to the last } (DOTALL = across lines)
    if not match:                                 # no JSON at all
        return fallback
    try:
        data = json.loads(match.group())          # parse the JSON text into a dict
    except json.JSONDecodeError:                  # broken JSON (missing quote, trailing comma...)
        return fallback
    return data if isinstance(data, dict) else fallback  # we only accept a JSON object


def ask_json(system: str, user: str, fallback: dict) -> dict:
    """Ask the LLM for JSON. If the reply can't be parsed, return `fallback`."""
    text, _ = ask_llm_cached(system, user, cache_if=lambda t: parse_json(t, None) is not None)
    return parse_json(text, fallback)
