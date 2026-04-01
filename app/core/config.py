from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    def __init__(self) -> None:
        self.supabase_url = os.getenv("SUPABASE_URL", "").strip()
        self.supabase_service_role_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
        self.openai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.environment = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.log_level = os.getenv("LOG_LEVEL", "info").strip().lower()
        self.vector_dimension = int(os.getenv("VECTOR_DIMENSION", "1536"))

        if not self.supabase_url or not self.supabase_service_role_key:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required.")


settings = Settings()
