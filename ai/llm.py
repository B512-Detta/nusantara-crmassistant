"""Setup LLM (Gemini via LangChain). Model dibaca dari env supaya mudah diganti."""
import os
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

def get_llm(model: str | None = None, temperature: float = 0.0):
    return ChatGoogleGenerativeAI(
        model=model or os.getenv("LLM_MODEL", "gemini-3.5-flash-lite"),
        temperature=temperature,
    )
