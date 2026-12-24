"""Talks to Google for sign-in. Standard OAuth "authorization code" flow.

1. We send the browser to Google with a random `state`.
2. Google sends it back with a one-time `code`.
3. We swap the code (plus our client secret) for an access token, over TLS, directly with Google.
4. We ask Google who that token belongs to.

Because steps 3 and 4 are direct server-to-Google calls, we can trust the answer without parsing
signed tokens ourselves.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
TIMEOUT_SECONDS = 15


class LoginError(Exception):
    """A sign-in problem with a message that is safe to show the user."""


@dataclass(frozen=True)
class GoogleProfile:
    sub: str
    email: str
    email_verified: bool
    name: str


class GoogleClient:
    def __init__(self, client_id: str, client_secret: str) -> None:
        self._client_id = client_id
        self._client_secret = client_secret

    def authorization_url(self, redirect_uri: str, state: str) -> str:
        query = urlencode({
            "client_id": self._client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",  # let people pick the right Google account
        })
        return f"{AUTHORIZE_URL}?{query}"

    def fetch_profile(self, code: str, redirect_uri: str) -> GoogleProfile:
        try:
            token = httpx.post(TOKEN_URL, timeout=TIMEOUT_SECONDS, data={
                "code": code,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            })
            if token.status_code != 200:
                raise LoginError("Google didn't accept the sign-in. Please try again.")
            info = httpx.get(
                USERINFO_URL,
                headers={"Authorization": f"Bearer {token.json()['access_token']}"},
                timeout=TIMEOUT_SECONDS,
            )
            if info.status_code != 200:
                raise LoginError("Couldn't read your Google profile. Please try again.")
            data = info.json()
            return GoogleProfile(
                sub=str(data["sub"]),
                email=str(data["email"]),
                email_verified=bool(data.get("email_verified")),
                name=str(data.get("name", "")),
            )
        except httpx.HTTPError as exc:
            raise LoginError("Couldn't reach Google. Check your connection and try again.") from exc
        except (KeyError, ValueError) as exc:
            raise LoginError("Google sent back something unexpected. Please try again.") from exc
