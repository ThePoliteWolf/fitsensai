"""Phone-install ("PWA") requirements. If any of these break, phones quietly stop offering the install."""

import json
import re
import struct
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parent.parent / "app" / "static"


def manifest() -> dict:
    return json.loads((STATIC / "manifest.webmanifest").read_text())


def png_size(path: Path) -> tuple[int, int]:
    """Read width/height from the PNG header, so we trust the file, not its name."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} is not a PNG"
    return struct.unpack(">II", data[16:24])


def icon_path(src: str) -> Path:
    return STATIC / src.removeprefix("/static/")


def test_manifest_has_what_browsers_require():
    m = manifest()
    assert m["name"] and m["short_name"]
    assert m["start_url"] == "/"
    assert m["display"] in {"standalone", "fullscreen", "minimal-ui"}  # "browser" would not feel like an app
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", m["theme_color"])
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", m["background_color"])


def test_short_name_fits_under_a_home_screen_icon():
    assert len(manifest()["short_name"]) <= 12


@pytest.mark.parametrize("icon", manifest()["icons"], ids=lambda i: f'{i["purpose"]}-{i["sizes"]}')
def test_every_declared_icon_exists_with_the_declared_size(icon):
    width, height = png_size(icon_path(icon["src"]))
    assert f"{width}x{height}" == icon["sizes"]


def test_has_the_sizes_android_requires_and_a_maskable_icon():
    icons = manifest()["icons"]
    sizes = {i["sizes"] for i in icons if i["purpose"] == "any"}
    assert {"192x192", "512x512"} <= sizes
    assert any(i["purpose"] == "maskable" and i["sizes"] == "512x512" for i in icons)


def test_iphone_icon_is_exactly_180px_and_opaque():
    path = STATIC / "icons" / "apple-touch-icon.png"
    assert png_size(path) == (180, 180)
    colour_type = path.read_bytes()[25]
    assert colour_type == 2  # 2 = RGB with no alpha: iOS paints transparency black


def test_manifest_and_icons_are_public(client):
    # A phone fetches these without a session cookie.
    response = client.get("/static/manifest.webmanifest")
    assert response.status_code == 200
    assert "json" in response.headers["content-type"]
    assert client.get("/static/icons/icon-192.png").status_code == 200


def assert_installable(html: str) -> None:
    assert 'rel="manifest" href="/static/manifest.webmanifest"' in html
    assert 'rel="apple-touch-icon" href="/static/icons/apple-touch-icon.png"' in html
    assert 'rel="icon"' in html
    assert 'name="apple-mobile-web-app-capable"' in html


def test_login_page_links_the_manifest_and_icons(client):
    assert_installable(client.get("/login").text)


def test_home_page_links_the_manifest_and_icons(logged_in):
    assert_installable(logged_in.get("/").text)
