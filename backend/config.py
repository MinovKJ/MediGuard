"""
MediGuard Configuration Module
Loads environment variables and provides app-wide configuration.
"""

import os
from dotenv import load_dotenv

# Load .env file from project root
load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), '.env'))


class Config:
    """Application configuration loaded from environment variables."""

    # Google AI
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    # Security
    ENCRYPTION_KEY: str = os.getenv("ENCRYPTION_KEY", "mediguard-dev-key")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "mediguard-jwt-secret")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRY_HOURS: int = 24

    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./mediguard.db")

    # Application
    APP_NAME: str = "MediGuard"
    APP_VERSION: str = "1.0.0"
    APP_DESCRIPTION: str = "AI-Powered Medication Safety & Management Agent"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # File Upload
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB
    ALLOWED_IMAGE_TYPES: list = ["image/jpeg", "image/png", "image/webp", "image/heic"]

    # Data paths
    BASE_DIR: str = os.path.dirname(os.path.dirname(__file__))
    DATA_DIR: str = os.path.join(os.path.dirname(__file__), "data")
    DRUG_DB_PATH: str = os.path.join(DATA_DIR, "drug_interactions.json")
    DRUG_CATEGORIES_PATH: str = os.path.join(DATA_DIR, "drug_categories.json")

    @classmethod
    def validate(cls) -> bool:
        """Validate that all required configuration is present."""
        if not cls.GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY is required. Set it in .env file.")
        return True


config = Config()
