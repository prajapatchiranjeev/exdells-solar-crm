import os
from pathlib import Path

DEFAULT_DATA_DIR = Path.home() / ".exdells_local_growth_ai"

DATA_DIR = Path(
    os.getenv("EXDELLS_GOOGLE_DATA_DIR", str(DEFAULT_DATA_DIR))
)

CREDENTIALS_FILE = DATA_DIR / "client_secret.json"

SCOPES = [
    "https://www.googleapis.com/auth/business.manage"
]

REDIRECT_URI = os.getenv(
    "EXDELLS_GOOGLE_REDIRECT_URI",
    "http://localhost:8501/Exdells_Local_Growth_AI"
)
