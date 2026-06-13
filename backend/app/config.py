from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # GitHub
    github_token: str
    github_username: str
    github_stars_per_page: int = 100

    # Database
    database_url: str

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Pinecone
    pinecone_api_key: str
    pinecone_index_name: str = "stargraph"

    # OpenAI
    openai_api_key: str
    embedding_model: str = "text-embedding-3-large"
    embedding_dimensions: int = 3072

    # Anthropic
    anthropic_api_key: str
    llm_model_fast: str = "claude-haiku-4-5-20251001"
    llm_model_default: str = "claude-sonnet-4-6"
    llm_model_heavy: str = "claude-opus-4-6"

    # Server
    cors_origins: str = "http://localhost:3000"  # comma-separated
    log_level: str = "INFO"

    # Obsidian (optional — leave token empty to disable the integration)
    obsidian_vault_path: str = ""
    obsidian_api_url: str = "https://127.0.0.1:27124"
    obsidian_api_token: str = ""
    obsidian_root_folder: str = "Stargraph"

    # Monitoring (optional)
    sentry_dsn: str = ""

    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    model_config = {"env_file": ".env", "extra": "ignore"}


def get_settings() -> Settings:
    return Settings()
