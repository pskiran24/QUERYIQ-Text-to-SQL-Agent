
from backend.llm.factory import get_llm
from backend.llm.config import get_llm_config


def test_provider():

    config = get_llm_config()

    print("Initializing LLM provider...")
    llm = get_llm()

    print("Provider:", config.provider)
    print("Model:", config.ollama_model if config.provider == "ollama"
          else config.gemini_model)

    response = llm.invoke(
        "Reply with exactly: SQL AGENT READY"
    )

    print("\nLLM Response:")
    print(response.content)


if __name__ == "__main__":
    test_provider()
