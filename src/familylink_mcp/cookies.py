"""Where the parent's Google session comes from.

FAMILYLINK_COOKIES=chrome (default)
    Read Chrome's cookie store with browser_cookie3.

FAMILYLINK_COOKIES=cdp
    Start Edge or Chrome headless on a dedicated profile, open familylink.google.com so the
    browser refreshes its rotating session cookies, and take them over the DevTools protocol.
    Use this on Windows: Chrome 127+ and Edge encrypt cookies with app-bound encryption (v20),
    which browser_cookie3 cannot decrypt, and lock the cookie database while they run.
    Sign in once with `familylink-mcp login`.

    FAMILYLINK_BROWSER  browser executable (default: Edge, then Chrome, at their usual paths)
    FAMILYLINK_PROFILE  profile directory (default: ~/.familylink-mcp/profile)
"""

import http.cookiejar
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import browser_cookie3

from .client import ORIGIN, fail

PAGE_SETTLE_S = 8
START_TIMEOUT_S = 30
BROWSER_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "microsoft-edge", "google-chrome", "chromium",
]


def source() -> str:
    return os.environ.get("FAMILYLINK_COOKIES", "chrome").lower()


def profile_dir() -> Path:
    return Path(os.environ.get("FAMILYLINK_PROFILE") or Path.home() / ".familylink-mcp" / "profile")


def browser_path() -> str:
    configured = os.environ.get("FAMILYLINK_BROWSER")
    found = configured or next((p for p in BROWSER_CANDIDATES if Path(p).exists() or shutil.which(p)), None)
    return found or fail("No Edge or Chrome found; set FAMILYLINK_BROWSER")


def to_jar(cookies: list[dict]) -> http.cookiejar.CookieJar:
    jar = http.cookiejar.CookieJar()
    for c in cookies:
        jar.set_cookie(http.cookiejar.Cookie(
            version=0, name=c["name"], value=c["value"], port=None, port_specified=False,
            domain=c["domain"], domain_specified=True, domain_initial_dot=c["domain"].startswith("."),
            path=c.get("path", "/"), path_specified=True, secure=c.get("secure", False),
            expires=int(c["expires"]) if c.get("expires", -1) > 0 else None,
            discard=False, comment=None, comment_url=None, rest={},
        ))
    return jar


def wait_for_port(port_file: Path) -> tuple[str, str]:
    deadline = time.time() + START_TIMEOUT_S
    while time.time() < deadline:
        lines = port_file.read_text().split() if port_file.exists() else []
        if len(lines) >= 2:
            return lines[0], lines[1]
        time.sleep(0.3)
    return fail(f"Browser did not start; close any window using {profile_dir()} and retry")


def call(ws, msg_id: int, method: str, params: dict | None = None) -> dict:
    ws.send(json.dumps({"id": msg_id, "method": method, "params": params or {}}))
    while True:
        msg = json.loads(ws.recv(timeout=15))
        if msg.get("id") == msg_id:
            return msg.get("result") or fail(f"{method}: {msg.get('error')}")


def cdp_cookies() -> list[dict]:
    from websockets.sync.client import connect

    profile = profile_dir()
    port_file = profile / "DevToolsActivePort"
    port_file.unlink(missing_ok=True)
    proc = subprocess.Popen(
        [browser_path(), "--headless=new", f"--user-data-dir={profile}", "--remote-debugging-port=0",
         "--no-first-run", "--no-default-browser-check", "--disable-extensions", "about:blank"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        port, path = wait_for_port(port_file)
        with connect(f"ws://127.0.0.1:{port}{path}", max_size=None, open_timeout=10) as ws:
            call(ws, 1, "Target.createTarget", {"url": f"{ORIGIN}/"})
            time.sleep(PAGE_SETTLE_S)
            cookies = call(ws, 2, "Storage.getCookies")["cookies"]
            ws.send(json.dumps({"id": 3, "method": "Browser.close"}))
    finally:
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
    return [c for c in cookies if c["domain"].endswith("google.com")]


def load_jar():
    return to_jar(cdp_cookies()) if source() == "cdp" else browser_cookie3.chrome(domain_name="google.com")


def login() -> None:
    profile_dir().mkdir(parents=True, exist_ok=True)
    subprocess.Popen([browser_path(), f"--user-data-dir={profile_dir()}", "--no-first-run",
                      "--no-default-browser-check", f"{ORIGIN}/"])
    print(f"Sign in as the parent in the window that opened, wait for the overview, then close it.\nProfile: {profile_dir()}")
