"""Configure the Streamlit process from explicit API settings."""

from typing import Literal

import streamlit as st
from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict

from support_desk.ui import ApiClient, render_app


class UiSettings(BaseSettings):
    """Configure the operator interface.

    Attributes:
        api_url:
            Root URL of the Support Desk API.
        authentication_mode:
            Operator authentication mode used by the interface.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=False,
        case_sensitive=True,
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    api_url: HttpUrl = Field(
        default=HttpUrl("http://127.0.0.1:8000"),
        validation_alias="SUPPORT_DESK_API_URL",
        description="Root URL of the Support Desk API.",
    )
    authentication_mode: Literal["local", "cognito"] = Field(
        default="local",
        validation_alias="SUPPORT_DESK_UI_AUTH_MODE",
        description="Operator authentication mode used by the interface.",
    )


def main() -> None:
    """Render the configured Streamlit operator interface."""

    settings = UiSettings()
    if settings.authentication_mode == "local":
        client = ApiClient(str(settings.api_url))
        render_app(client, client)
        return

    if not st.user.is_logged_in:
        _render_login()
        return

    access_token = st.user.tokens.get("access")
    if not isinstance(access_token, str) or not access_token:
        _render_missing_access_token()
        return

    client = ApiClient(str(settings.api_url), access_token=access_token)
    render_app(client, client, operator_email=_operator_email())


def _render_login() -> None:
    """Prompt an unauthenticated operator to use the configured provider."""

    st.set_page_config(page_title="Support Desk", page_icon="💬")
    st.title("Support Desk")
    st.caption("Draft Boardlight product guidance from authored evidence.")
    st.info("Sign in with the approved Google account to continue.")
    if st.button("Sign in", type="primary"):
        st.login()


def _render_missing_access_token() -> None:
    """Fail closed when the authenticated session has no API access token."""

    st.set_page_config(page_title="Support Desk", page_icon="💬")
    st.title("Support Desk")
    st.error("The operator session is incomplete. Sign out and try again.")
    if st.button("Sign out"):
        st.logout()


def _operator_email() -> str | None:
    """Read the optional display email from trusted session claims.

    Returns:
        Operator email when Cognito supplied a nonempty string.
    """

    email = st.user.get("email")
    return email if isinstance(email, str) and email else None


if __name__ == "__main__":
    main()
