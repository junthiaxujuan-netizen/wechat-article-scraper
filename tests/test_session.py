from __future__ import annotations

from pathlib import Path

import pytest

from wechat_scraper.config import Config
from wechat_scraper.exceptions import CookieError
from wechat_scraper.session import WeChatSession

FIXTURES = Path(__file__).parent / "fixtures"


def _make_config(cookies_file: str | Path = "") -> Config:
    return Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=MzTest",
        cookies_file=Path(str(cookies_file)) if cookies_file else None,
    )


def test_load_cookies_success():
    cfg = _make_config(FIXTURES / "sample_cookies.txt")
    session = WeChatSession(cfg)
    count = session.load_cookies(FIXTURES / "sample_cookies.txt")
    assert count >= 5


def test_load_cookies_empty_file():
    cfg = _make_config(FIXTURES / "sample_cookies_empty.txt")
    session = WeChatSession(cfg)
    with pytest.raises(CookieError, match="为空"):
        session.load_cookies(FIXTURES / "sample_cookies_empty.txt")


def test_load_cookies_non_existent():
    cfg = _make_config()
    session = WeChatSession(cfg)
    with pytest.raises(CookieError, match="不存在"):
        session.load_cookies(Path("/nonexistent/cookies.txt"))


def test_session_default_headers():
    cfg = _make_config()
    session = WeChatSession(cfg)
    assert session.session.headers["Referer"] == "https://mp.weixin.qq.com/"
    assert "Mozilla" in session.session.headers["User-Agent"]


def test_session_custom_user_agent():
    cfg = _make_config()
    cfg.user_agent = "CustomAgent/1.0"
    session = WeChatSession(cfg)
    assert session.session.headers["User-Agent"] == "CustomAgent/1.0"


def test_load_cookies_sets_mp_cookies():
    cfg = _make_config(FIXTURES / "sample_cookies.txt")
    session = WeChatSession(cfg)
    session.load_cookies(FIXTURES / "sample_cookies.txt")

    cookie_jar = session.session.cookies
    assert cookie_jar.get("rewardsn", domain=".mp.weixin.qq.com") == "test_rewardsn"
    assert cookie_jar.get("slave_user", domain=".mp.weixin.qq.com") == "test_user"
