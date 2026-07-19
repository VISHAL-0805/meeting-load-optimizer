
import os
from dotenv import load_dotenv
import logging

load_dotenv()

class Config:
    DB_URL = os.getenv("DATABASE_URL", "sqlite:///meetings.db")
    LLM_API_URL = os.getenv("LLM_API_URL", "http://localhost:11434/api/generate")
    LLM_MODEL = os.getenv("LLM_MODEL", "gemma3:4b")
    LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "90"))
    CACHE_ENABLED = os.getenv("CACHE_ENABLED", "True").lower() == "true"
    CACHE_TTL = int(os.getenv("CACHE_TTL", "300"))
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "meeting_optimizer.log")
    TOP_MANAGERS = os.getenv("TOP_MANAGERS", "Hank,Grace,Ivy").split(",")
    HIGH_PRIORITY_AGENDA_KEYWORDS = os.getenv("HIGH_PRIORITY_AGENDA_KEYWORDS",
     "strategy,budget,roadmap,crisis,executive,urgent").split(",")
    @classmethod
    def setup_logging(cls):
        level = getattr(logging, cls.LOG_LEVEL.upper(), logging.INFO)
        handlers = []
        # safe file handler (use encoding)
        try:
            handlers.append(logging.FileHandler(cls.LOG_FILE, encoding="utf-8"))
        except Exception:
            handlers.append(logging.StreamHandler())
        handlers.append(logging.StreamHandler())

        logging.basicConfig(
            level=level,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=handlers
        )

# initialize logger once
Config.setup_logging()
logger = logging.getLogger("meeting_optimizer")
