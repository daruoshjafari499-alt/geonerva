from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """App configuration, loaded from environment variables (see .env.example)."""
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    environment: str = "development"
    web_origin: str = "http://localhost:3000"
    max_upload_size_bytes: int = 50 * 1024 * 1024  # 50 MB, Sprint 2 Part 1 default

    class Config:
        env_file = ".env"


settings = Settings()
