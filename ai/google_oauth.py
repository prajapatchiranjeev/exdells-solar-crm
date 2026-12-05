import os
import json
import base64
from urllib.parse import urlparse

from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError

from .google_config import CREDENTIALS_FILE, SCOPES, REDIRECT_URI
from .google_token_store import save_value, load_value


def _get_client_config():
    encoded = os.getenv("EXDELLS_GOOGLE_CLIENT_CONFIG_B64", "").strip()

    if encoded:
        try:
            decoded = base64.b64decode(encoded, validate=True)
            config = json.loads(decoded.decode("utf-8"))

            if config.get("web") or config.get("installed"):
                return config

            raise ValueError("Google OAuth JSON must contain web or installed config.")

        except Exception as exc:
            raise ValueError(
                "EXDELLS_GOOGLE_CLIENT_CONFIG_B64 is invalid. "
                "Check the Base64-encoded Google OAuth client JSON."
            ) from exc

    if CREDENTIALS_FILE.exists():
        with CREDENTIALS_FILE.open("r", encoding="utf-8") as file:
            return json.load(file)

    raise FileNotFoundError(
        "Google OAuth credentials not found. Configure "
        "EXDELLS_GOOGLE_CLIENT_CONFIG_B64 on Render or provide "
        f"the local file: {CREDENTIALS_FILE}"
    )


def load_credentials():
    token_json = load_value("google_token")

    if not token_json:
        return None

    try:
        token_data = json.loads(token_json)
        credentials = Credentials.from_authorized_user_info(
            token_data,
            SCOPES
        )
    except (ValueError, TypeError, json.JSONDecodeError):
        return None

    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError:
            return None

        save_value("google_token", credentials.to_json())

    return credentials if credentials.valid else None


def create_oauth_flow(state=None, code_verifier=None):
    redirect = urlparse(REDIRECT_URI)

    if (
        redirect.scheme == "http"
        and redirect.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

    flow = Flow.from_client_config(
        _get_client_config(),
        scopes=SCOPES,
        state=state,
        code_verifier=code_verifier
    )

    flow.redirect_uri = REDIRECT_URI
    return flow


def get_authorization_url():
    flow = create_oauth_flow()

    authorization_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent"
    )

    return authorization_url, state, flow.code_verifier


def complete_authorization(
    authorization_response,
    state,
    code_verifier
):
    flow = create_oauth_flow(
        state=state,
        code_verifier=code_verifier
    )

    flow.fetch_token(
        authorization_response=authorization_response
    )

    credentials = flow.credentials
    save_value("google_token", credentials.to_json())

    return credentials
