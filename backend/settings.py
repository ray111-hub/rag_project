import os


def get_required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required env var: {name}")
    return value


def get_supabase_config() -> dict:
    return {
        "url": get_required_env("SUPABASE_URL"),
        "anon_key": get_required_env("SUPABASE_ANON_KEY"),
        "service_role_key": os.getenv("SUPABASE_SERVICE_ROLE_KEY"),
    }


def get_openai_config() -> dict:
    return {
        "api_key": get_required_env("OPENAI_API_KEY"),
        "base_url": os.getenv("OPENAI_BASE_URL"),
        "chat_model": os.getenv("OPENAI_CHAT_MODEL", "qwen-max"),
        "embedding_model": os.getenv("OPENAI_EMBEDDING_MODEL"),
        "embedding_dim": int(os.getenv("OPENAI_EMBEDDING_DIM", "1536")),
    }
