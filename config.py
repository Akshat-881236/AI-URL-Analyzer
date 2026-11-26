import os
from dotenv import load_dotenv

# Load .env file at startup
load_dotenv()


class Config:
    """Base configuration with sensible defaults."""
    SECRET_KEY = os.getenv("SECRET_KEY", "default-dev-secret-key-change-me")
    
    # Google Gemini API
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-lite-latest").strip()
    AI_REQUEST_TIMEOUT = int(os.getenv("AI_REQUEST_TIMEOUT", "30"))
    AI_MAX_RETRIES = int(os.getenv("AI_MAX_RETRIES", "2"))
    
    # URL Fetcher & Scraper Limits
    FETCH_TIMEOUT = int(os.getenv("FETCH_TIMEOUT", "20"))
    MAX_RESPONSE_SIZE = int(os.getenv("MAX_RESPONSE_SIZE", str(2 * 1024 * 1024)))  # 2MB
    MAX_REDIRECTS = int(os.getenv("MAX_REDIRECTS", "3"))
    MAX_URL_LENGTH = int(os.getenv("MAX_URL_LENGTH", "2048"))
    
    # Security & Rate Limiting
    ALLOWED_HOSTS = [
        h.strip() for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()
    ]
    RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "20"))
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


class DevelopmentConfig(Config):
    DEBUG = True
    TESTING = False


class ProductionConfig(Config):
    DEBUG = False
    TESTING = False


class TestingConfig(Config):
    DEBUG = True
    TESTING = True
    RATE_LIMIT_PER_MINUTE = 1000  # High limit for automated test runner
    FETCH_TIMEOUT = 5


def get_config():
    env = os.getenv("FLASK_ENV", "development").lower()
    if env == "production":
        return ProductionConfig
    elif env == "testing":
        return TestingConfig
    return DevelopmentConfig
