import os
from pathlib import Path
from dotenv import load_dotenv


class Config:
    def __init__(self) -> None:
        load_dotenv(dotenv_path=Path(__file__).resolve().parent.parent / ".env")
        self.host = os.getenv("HOST", "0.0.0.0")
        self.port = os.getenv("PORT", "8000")
        self.secret_key = os.getenv("SECRET_KEY")
        self.redis_url = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
        self.redis_password = os.getenv("REDIS_PASSWORD", "")
        self.db_host = os.getenv("DB_HOST", "postgres")
        self.db_port = os.getenv("DB_PORT", "5432")
        self.db_user = os.getenv("DB_USER", "botrender")
        self.db_password = os.getenv("DB_PASSWORD", "")
        self.db_name = os.getenv("DB_NAME", "botrender")

        self.google_client_id = os.getenv("GOOGLE_CLIENT_ID", "")
        self.google_client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
        self.google_redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/google/callback")

        self.admin_email = (os.getenv("ADMIN_EMAIL") or "").strip().lower()

        self.inactivity_timeout = int(os.getenv("INACTIVITY_TIMEOUT_SECONDS", "900"))
        self.inactivity_timeout_seconds = self.inactivity_timeout

    def is_admin_email(self, email: str) -> bool:
        if not email or not self.admin_email:
            return False
        return email.strip().lower() == self.admin_email


config = Config()
