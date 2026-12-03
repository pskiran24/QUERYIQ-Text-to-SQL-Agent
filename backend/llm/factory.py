
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama

from backend.llm.config import get_llm_config


def get_llm() -> BaseChatModel:
    """
    Initialize the configured LLM provider.

    Returns:
        BaseChatModel: Gemini or Ollama chat model.
    """

    config = get_llm_config()

    if config.provider == "gemini":

        return ChatGoogleGenerativeAI(
            model=config.gemini_model,
            google_api_key=config.gemini_api_key,
            temperature=config.temperature,
        )

    elif config.provider == "ollama":

        return ChatOllama(
            model=config.ollama_model,
            base_url=config.ollama_base_url,
            temperature=config.temperature,
        )

    raise ValueError(
        f"Unsupported LLM provider: {config.provider}"
    )
