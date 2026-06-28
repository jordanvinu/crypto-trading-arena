import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Find the project directory
BASE_DIR = Path(__file__).resolve().parent

# Load environment variables
env_path = BASE_DIR / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    print(f"WARNING: .env file not found at {env_path}. Using system environment defaults.")

# Core Settings
IS_DRY_RUN = os.getenv("IS_DRY_RUN", "True").lower() in ("true", "1", "yes")
STARTING_CAPITAL = float(os.getenv("STARTING_CAPITAL", "100.0"))
FEE_RATE = float(os.getenv("FEE_RATE", "0.002")) # Default 0.2% trading fee rate

# Allocations
AEGIS_ALLOC_PCT = float(os.getenv("AEGIS_ALLOCATION_PCT", "33.33"))
VANGUARD_ALLOC_PCT = float(os.getenv("VANGUARD_ALLOCATION_PCT", "33.33"))
PHOENIX_ALLOC_PCT = float(os.getenv("PHOENIX_ALLOCATION_PCT", "33.34"))

# Verify allocations sum to ~100
total_alloc = AEGIS_ALLOC_PCT + VANGUARD_ALLOC_PCT + PHOENIX_ALLOC_PCT
if abs(total_alloc - 100.0) > 0.1:
    print(f"WARNING: Allocation percentages sum to {total_alloc}%, not 100%. Adjusting to equal split.")
    AEGIS_ALLOC_PCT = 33.33
    VANGUARD_ALLOC_PCT = 33.33
    PHOENIX_ALLOC_PCT = 33.34

# Exchange Settings
EXCHANGE_ID = os.getenv("EXCHANGE_ID", "kraken").lower()
EXCHANGE_API_KEY = os.getenv("EXCHANGE_API_KEY", "")
EXCHANGE_API_SECRET = os.getenv("EXCHANGE_API_SECRET", "")

# Paper Trading Execution Settings
USE_PAPER_TRADING = os.getenv("USE_PAPER_TRADING", "False").lower() in ("true", "1", "yes")
ALPACA_API_KEY = os.getenv("ALPACA_API_KEY", "")
ALPACA_API_SECRET = os.getenv("ALPACA_API_SECRET", "")

# Solana Jito MEV Execution
SOLANA_RPC_URL = os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
SOLANA_PRIVATE_KEY = os.getenv("SOLANA_PRIVATE_KEY", "")
JITO_BLOCK_ENGINE_URL = os.getenv("JITO_BLOCK_ENGINE_URL", "https://mainnet.block-engine.jito.wtf")
JITO_TIP_LAMPORTS = int(os.getenv("JITO_TIP_LAMPORTS", "100000")) # Default 0.0001 SOL tip

# PostgreSQL Database Configuration (Graceful Fallback to SQLite)
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "changeme")
POSTGRES_DB = os.getenv("POSTGRES_DB", "crypto_arena")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")

# Telegram Bot Settings
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Multi-channel support: comma-separated list of allowed chat IDs (owner + friends)
# e.g. ALLOWED_CHAT_IDS=1639221376,987654321
_allowed_raw = os.getenv("ALLOWED_CHAT_IDS", TELEGRAM_CHAT_ID)
ALLOWED_CHAT_IDS = [cid.strip() for cid in _allowed_raw.split(",") if cid.strip()]

# Per-bot dedicated channel IDs (optional - set these to route each bot to its own channel)
# Create a new Telegram group, invite @YourBotName as admin, then put the group's chat ID here
ALICE_CHAT_ID  = os.getenv("ALICE_CHAT_ID", "")
BOB_CHAT_ID    = os.getenv("BOB_CHAT_ID", "")
CHARLIE_CHAT_ID = os.getenv("CHARLIE_CHAT_ID", "")

# LLM API Keys
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", "")
if "your_gemini" in GEMINI_API_KEY: GEMINI_API_KEY = ""
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
if "your_openrouter" in OPENROUTER_API_KEY: OPENROUTER_API_KEY = ""
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
if "your_openai" in OPENAI_API_KEY: OPENAI_API_KEY = ""
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
if "your_deepseek" in DEEPSEEK_API_KEY: DEEPSEEK_API_KEY = ""

# Ollama (Local AI) Settings
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_RESEARCH_MODEL = os.getenv("OLLAMA_RESEARCH_MODEL", "deepseek-r1:8b")
OLLAMA_FAST_MODEL = os.getenv("OLLAMA_FAST_MODEL", "qwen2.5:7b")

# Dashboard Authentication
DASHBOARD_USERNAME = os.getenv("DASHBOARD_USERNAME", "admin")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "changeme")
GUEST_USERNAME = os.getenv("GUEST_USERNAME", "guest")
GUEST_PASSWORD = os.getenv("GUEST_PASSWORD", "guest999!")
INVITE_CODE = os.getenv("INVITE_CODE", "")

# Directory paths for bot data
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Logs and Dashboard files
DASHBOARD_DATA_FILE = DATA_DIR / "dashboard_data.json"
TRADE_LOGS_FILE = DATA_DIR / "trade_history.json"
SYSTEM_LOGS_FILE = DATA_DIR / "system.log"
DATABASE_FILE = DATA_DIR / "arena.db"

def get_exchange_credentials():
    """Returns credentials, handles warning logs if empty."""
    if not IS_DRY_RUN and (not EXCHANGE_API_KEY or not EXCHANGE_API_SECRET):
        print("CRITICAL ERROR: Live trading is enabled (IS_DRY_RUN=False) but Exchange API credentials are empty!")
        sys.exit(1)
    return EXCHANGE_ID, EXCHANGE_API_KEY, EXCHANGE_API_SECRET

def has_telegram_config() -> bool:
    """Checks if Telegram integration is configured."""
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID and 
                "your_telegram" not in TELEGRAM_BOT_TOKEN and 
                "your_telegram" not in TELEGRAM_CHAT_ID)

