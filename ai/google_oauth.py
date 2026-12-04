import os
from urllib.parse import urlparse
from google_auth_oauthlib.flow import Flow
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError

from .google_config import (
    CREDENTIALS_FILE,
    TOKEN_FILE,
    SCOPES,
    REDIRECT_URI,
)


def load_credentials():
    if not TOKEN_FILE.exists():
        return None

    credentials = Credentials.from_authorized_user_file(
        str(TOKEN_FILE),
        SCOPES
    )

    if credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(Request())
        except RefreshError:
            # Token was revoked or rejected. Preserve the old file
            # until a fresh Google authorization replaces it.
            return None

        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8"
        )

    return credentials if credentials.valid else None


def create_oauth_flow(state=None, code_verifier=None):
    redirect = urlparse(REDIRECT_URI)

    # Allow HTTP OAuth transport only for local development.
    if (
        redirect.scheme == "http"
        and redirect.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"

    if not CREDENTIALS_FILE.exists():
        raise FileNotFoundError(
            f"OAuth credentials not found: {CREDENTIALS_FILE}"
        )

    flow = Flow.from_client_secrets_file(
        str(CREDENTIALS_FILE),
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

    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(
        credentials.to_json(),
        encoding="utf-8"
    )

    return credentials
