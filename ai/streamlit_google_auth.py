import json
from urllib.parse import urlencode

import streamlit as st

from .google_config import REDIRECT_URI
from .google_token_store import save_value, load_value, delete_value
from .google_oauth import (
    get_authorization_url,
    complete_authorization,
    load_credentials,
)


def save_oauth_state(state, code_verifier):
    payload = json.dumps({
        "state": state,
        "code_verifier": code_verifier
    })
    save_value("oauth_state", payload)


def load_oauth_state():
    saved = load_value("oauth_state")

    if not saved:
        return None

    try:
        return json.loads(saved)
    except (ValueError, TypeError):
        return None


def clear_oauth_state():
    delete_value("oauth_state")


def render_google_connection():
    st.subheader("Google Business Profile Connection")

    params = st.query_params
    code = params.get("code")
    returned_state = params.get("state")
    error = params.get("error")

    if error:
        clear_oauth_state()
        st.error(f"Google authorization was not completed: {error}")
        st.query_params.clear()

    elif code:
        saved = load_oauth_state()

        if (
            not saved
            or returned_state != saved.get("state")
            or not saved.get("code_verifier")
        ):
            st.error(
                "OAuth verification failed. "
                "Please start a fresh Google connection."
            )
        else:
            try:
                authorization_response = (
                    REDIRECT_URI + "?" + urlencode(dict(params))
                )

                complete_authorization(
                    authorization_response,
                    saved["state"],
                    saved["code_verifier"]
                )

                clear_oauth_state()
                st.query_params.clear()
                st.success("Google account connected successfully.")
                st.rerun()

            except Exception as exc:
                st.error(f"Google authorization failed: {exc}")

    credentials = load_credentials()

    if credentials and credentials.valid:
        st.session_state["google_connected"] = True
        st.success("Google account is connected.")
        st.caption("OAuth token is stored encrypted in the Exdells database.")

    else:
        st.session_state["google_connected"] = False

        try:
            authorization_url, state, verifier = get_authorization_url()
            save_oauth_state(state, verifier)

            st.info(
                "Connect the Google account that manages the Exdells "
                "Business Profile."
            )

            st.link_button(
                "Connect Google Business Profile",
                authorization_url,
                type="primary"
            )

        except Exception as exc:
            st.error(f"Could not start Google authorization: {exc}")
