"""Security headers on every response, including static files and errors.

The Content-Security-Policy only runs scripts served by this site. So even if some text slipped past escaping,
an injected <script> or onclick="" couldn't run, and no third-party CDN can change the code people's health
data passes through.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' https://fonts.googleapis.com",
    "style-src-attr 'unsafe-inline'",  # progress bars set style="width: N%"; attributes can't run code
    "font-src https://fonts.gstatic.com",
    "img-src 'self'",
    "connect-src 'self'",  # htmx requests and voice uploads; Sarvam is only ever called by the server
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",  # nobody can frame the app to trick taps (clickjacking)
])

HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",  # frame-ancestors for older browsers
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=(), payment=(), usb=()",
}
# Browsers remember to use https for a year. Only sent by https deployments; never set includeSubDomains,
# because we don't own the parent domain (onrender.com).
HSTS = {"Strict-Transport-Security": "max-age=31536000"}


class SecurityHeaders:
    """Adds HEADERS (plus HSTS when `https` is true) to every http response. A route's own value wins."""

    def __init__(self, app: ASGIApp, https: bool) -> None:
        self.app = app
        self.headers = HEADERS | (HSTS if https else {})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)
