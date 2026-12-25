"""Security headers, and the page rules that let the strict Content-Security-Policy work."""

import base64
import hashlib
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.security_headers import CONTENT_SECURITY_POLICY
from tests.helpers import fake_llm

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "app" / "templates"
STATIC = ROOT / "app" / "static"
HTMX_2_0_4_SRI = "HGfztofotfshcF7+8n44JQL2oJmowVChPTg48S+jvZoztPfvwD79OC/LTtG6dMp+"  # as published by htmx.org


@pytest.mark.parametrize("path", ["/login", "/", "/static/app.js", "/healthz", "/no-such-page"])
def test_every_response_has_the_security_headers(client, path):
    headers = client.get(path).headers
    assert headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert headers["referrer-policy"] == "same-origin"
    assert "microphone=(self)" in headers["permissions-policy"]  # voice logging still works


def test_only_this_sites_own_scripts_may_run():
    policy = dict(directive.split(" ", 1) for directive in CONTENT_SECURITY_POLICY.split("; "))
    assert policy["script-src"] == "'self'"  # no CDNs, no inline <script>, no eval
    assert policy["frame-ancestors"] == "'none'"
    assert "unsafe" not in policy["default-src"] + policy["style-src"]


def test_https_deployments_tell_browsers_to_stay_on_https(tmp_path):
    settings = Settings(
        _env_file=None, cookie_secure=True, database_url=f"sqlite:///{tmp_path / 'p.db'}",
        session_secret="s" * 40, google_client_id="1234567890-abcdef.apps.googleusercontent.com",
        google_client_secret="GOCSPX-abcdefghijklmnop", public_url="https://my-app.onrender.com",
    )
    with TestClient(create_app(settings, ask_llm=fake_llm)) as client:
        assert client.get("/healthz").headers["strict-transport-security"] == "max-age=31536000"


def test_local_development_does_not_pin_https(client):
    assert "strict-transport-security" not in client.get("/healthz").headers


@pytest.mark.parametrize("template", sorted(TEMPLATES.rglob("*.html")), ids=lambda path: path.name)
def test_templates_have_no_inline_code_the_policy_would_block(template):
    html = re.sub(r"\{#.*?#\}", "", template.read_text(), flags=re.DOTALL)  # {# comments #} never reach the page
    assert not re.search(r"<script(?![^>]*\bsrc=)", html), "inline <script>: move it into a file in app/static"
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler: use a data- attribute and app.js"
    assert "<style" not in html, "<style> block: put it in tailwind.input.css or app.css"


def test_pages_load_scripts_and_styles_only_from_this_site(logged_in):
    html = logged_in.get("/").text
    scripts = re.findall(r'<script[^>]*\bsrc="([^"]+)"', html)
    styles = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
    assert scripts and all(src.startswith("/static/") for src in scripts)
    assert all(href.startswith(("/static/", "https://fonts.googleapis.com/")) for href in styles)
    assert any(href.startswith("/static/tailwind.css") for href in styles)


def test_the_bundled_htmx_is_the_official_release():
    digest = hashlib.sha384((STATIC / "vendor" / "htmx-2.0.4.min.js").read_bytes()).digest()
    assert base64.b64encode(digest).decode() == HTMX_2_0_4_SRI


@pytest.mark.skipif(shutil.which("npx") is None, reason="rebuilding the CSS needs Node.js")
def test_the_built_css_matches_the_templates(tmp_path):
    fresh = tmp_path / "tailwind.css"
    subprocess.run([str(ROOT / "scripts" / "build_css.sh"), str(fresh)], check=True, capture_output=True, timeout=120)
    assert fresh.read_bytes() == (STATIC / "tailwind.css").read_bytes(), (
        "app/static/tailwind.css is out of date: run scripts/build_css.sh and commit the result")
