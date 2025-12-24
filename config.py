"""Configuration settings for the NG12 Cancer Risk Assessor."""

import os
from pathlib import Path
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Project paths
    BASE_DIR: Path = Path(__file__).resolve().parent  # project root
    DATA_DIR: Path = BASE_DIR / "data"
    VECTOR_DB_DIR: Path = DATA_DIR / "vector_db"
    PDF_PATH: Path = DATA_DIR / "suspected-cancer-recognition-and-referral-pdf-1837268071621.pdf"
    PATIENTS_PATH: Path = DATA_DIR / "patients.json"
    
    # Google Cloud / Vertex AI settings
    GOOGLE_CLOUD_PROJECT: str = ""
    GOOGLE_CLOUD_LOCATION: str = "us-central1"
    
    # Model settings
    GEMINI_MODEL: str = "gemini-1.5-flash-001"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    
    # Vector store settings
    COLLECTION_NAME: str = "ng12_guidelines"
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    TOP_K_RESULTS: int = 5
    
    # Chat settings
    MAX_CONVERSATION_HISTORY: int = 20
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


settings = get_settings()

