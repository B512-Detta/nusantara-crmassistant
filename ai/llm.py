"""Setup LLM (Gemini via LangChain). Model dibaca dari env supaya mudah diganti.

.env:
    LLM_MODEL=gemini-3.8-flash
    LLM_FALLBACK_MODELS=gemini-3.5-flash,gemini-3.1-flash-lite   # dicoba berurutan bila kena 429/503
    GOOGLE_API_KEY=...
"""
import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()


def model_names() -> list[str]:
    """Model utama + cadangan, berurutan."""
    main = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
    extra = [m.strip() for m in os.getenv("LLM_FALLBACK_MODELS", "").split(",") if m.strip()]
    return [main] + extra


@lru_cache(maxsize=None)
def get_llm(model: str | None = None, temperature: float = 0.0):
    return ChatGoogleGenerativeAI(
        model=model or model_names()[0],
        temperature=temperature,
        max_retries=1,
    )


def is_retryable(err: Exception) -> bool:
    """Error yang layak dicoba ulang dengan model cadangan (kuota habis / server penuh / model tidak tersedia)."""
    s = str(err)
    return any(code in s for code in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "NOT_FOUND"))
