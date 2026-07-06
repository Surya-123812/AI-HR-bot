"""
groq_client.py — Thin wrapper around Groq's Python SDK.
WHY: Isolates LLM provider. Swap Groq → OpenAI → Ollama here only.
"""
from groq import Groq
from backend.config import get_settings
from backend.utils.logger import get_logger
from typing import Optional, List, Dict

settings = get_settings()
logger = get_logger(__name__)

_client: Optional[Groq] = None


def get_groq_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.groq_api_key)
    return _client


def chat_completion(
    messages: List[Dict[str, str]],
    system_prompt: str = "",
    temperature: float = 0.3,
    max_tokens: int = 1024,
    json_mode: bool = False,
) -> str:
    """
    Send messages to Groq and return the text response.
    json_mode=True → asks the model to return strict JSON.
    """
    client = get_groq_client()

    full_messages = []
    if system_prompt:
        full_messages.append({"role": "system", "content": system_prompt})
    full_messages.extend(messages)

    kwargs = dict(
        model=settings.groq_model,
        messages=full_messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""
    except Exception as e:
        logger.error(f"Groq API error: {e}")
        raise
