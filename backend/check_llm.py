from dotenv import load_dotenv          # reads the .env file
import os                               # to read environment variables
from langchain_openai import ChatOpenAI # works with any OpenAI-compatible API

load_dotenv()                           # copies values from .env into os.environ

llm = ChatOpenAI(
    model=os.getenv("LLM_MODEL") or os.getenv("OPENAI_MODEL") or "gpt-4o-mini",  # first one that exists wins
    api_key=os.getenv("LLM_API_KEY") or os.getenv("OPENAI_API_KEY"),             # Groq key or OpenAI key
    base_url=os.getenv("LLM_BASE_URL"),     # None = normal OpenAI; Groq URL = use Groq
    temperature=0,                          # 0 = consistent answers
)
print(llm.invoke("Say 'AutoDS ready' and nothing else.").content)  # .content holds the text reply