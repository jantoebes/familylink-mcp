from familylink_mcp import cookies


def test_to_jar_keeps_domain_and_session_cookies():
    jar = cookies.to_jar([
        {"name": "SAPISID", "value": "abc", "domain": ".google.com", "path": "/", "secure": True, "expires": 2_000_000_000},
        {"name": "NID", "value": "x", "domain": "familylink.google.com", "expires": -1},
    ])
    by_name = {c.name: c for c in jar}
    assert by_name["SAPISID"].domain == ".google.com" and by_name["SAPISID"].domain_initial_dot
    assert by_name["SAPISID"].expires == 2_000_000_000
    assert by_name["NID"].expires is None


def test_source_defaults_to_chrome(monkeypatch):
    monkeypatch.delenv("FAMILYLINK_COOKIES", raising=False)
    assert cookies.source() == "chrome"
    monkeypatch.setenv("FAMILYLINK_COOKIES", "CDP")
    assert cookies.source() == "cdp"


def test_browser_path_prefers_env(monkeypatch):
    monkeypatch.setenv("FAMILYLINK_BROWSER", "/opt/browser")
    assert cookies.browser_path() == "/opt/browser"
