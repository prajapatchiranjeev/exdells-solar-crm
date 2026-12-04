from pathlib import Path

CREDENTIALS_FILE = (
    Path.home() / ".exdells_local_growth_ai" / "client_secret.json"
)

TOKEN_FILE = (
    Path.home() / ".exdells_local_growth_ai" / "google_token.json"
)

STATE_FILE = (
    Path.home() / ".exdells_local_growth_ai" / "oauth_state.json"
)

SCOPES = [
    "https://www.googleapis.com/auth/business.manage"
]

REDIRECT_URI = "http://localhost:8501/Exdells_Local_Growth_AI"
