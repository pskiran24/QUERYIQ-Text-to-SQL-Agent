
import os
from dataclasses import dataclass

from dotenv import load_dotenv
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env")


@dataclass
class LLMConfig:
    provider: str
    gemini_api_key: str | None
    gemini_model: str
    ollama_base_url: str
    ollama_model: str
    temperature: float


def get_llm_config() -> LLMConfig:
    """Load and validate LLM configuration."""

    provider = os.getenv(
        "LLM_PROVIDER", "gemini"
    ).strip().lower()

    if provider not in ("gemini", "ollama"):
        raise ValueError(
            "LLM_PROVIDER must be either 'gemini' or 'ollama'."
        )

    config = LLMConfig(
        provider=provider,
        gemini_api_key=os.getenv("GEMINI_API_KEY"),
        gemini_model=os.getenv(
            "GEMINI_MODEL", "gemini-2.5-flash"
        ),
        ollama_base_url=os.getenv(
            "OLLAMA_BASE_URL", "http://localhost:11434"
        ),
        ollama_model=os.getenv(
            "OLLAMA_MODEL", "llama3.2:3b"
        ),
        temperature=float(
            os.getenv("LLM_TEMPERATURE", "0")
        ),
    )

    if config.temperature < 0 or config.temperature > 2:
        raise ValueError("Temperature must be between 0 and 2.")

    if provider == "gemini" and not config.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY is required when using Gemini."
        )

    if provider == "ollama" and not config.ollama_model:
        raise ValueError(
            "OLLAMA_MODEL must be configured."
        )

    return config


if __name__ == "__main__":
    settings = get_llm_config()

    print("LLM configuration loaded successfully!")
    print("Provider:", settings.provider)
    print("Gemini model:", settings.gemini_model)
    print("Ollama model:", settings.ollama_model)
    print("Ollama URL:", settings.ollama_base_url)
    print("Temperature:", settings.temperature)
    print("API key configured:", bool(settings.gemini_api_key))
