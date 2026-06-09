import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

STORAGE_STATE_PATH = "storage/instagram/storage_state.json"
OUTPUT_DIR = "output"
MAX_POSTS = 5
MAX_COMMENTS_PER_POST = 100
MAX_SCROLL_ATTEMPTS = 10
MIN_DELAY_SECONDS = 2
MAX_DELAY_SECONDS = 5
PLAYWRIGHT_TIMEOUT_MS = 30000
HEADLESS_SCRAPE = True

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "5432"))
DB_NAME = os.getenv("DB_NAME", "postgres")
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
