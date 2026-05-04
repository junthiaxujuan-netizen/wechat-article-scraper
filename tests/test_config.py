from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from wechat_scraper.config import Config, load_config, validate_config
from wechat_scraper.exceptions import ParseError

FIXTURES = Path(__file__).parent / "fixtures"


def test_config_defaults():
    cfg = Config()
    assert cfg.request_delay == 3.0
    assert cfg.max_retries == 5
    assert cfg.page_size == 10
    assert cfg.resume is True
    assert cfg.verbose is False


def test_validate_config_missing_example_url():
    cfg = Config()
    with pytest.raises(ParseError, match="example_url|biz"):
        validate_config(cfg)


def test_validate_config_missing_cookies():
    """Cookie 现在是可选的，不会报错"""
    cfg = Config(example_url="https://mp.weixin.qq.com/s/test?__biz=Mz123")
    validate_config(cfg)  # 应该通过


def test_validate_config_cookies_not_exist(tmp_path):
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=Mz123",
        cookies_file=tmp_path / "nonexistent.txt",
    )
    with pytest.raises(ParseError, match="不存在"):
        validate_config(cfg)


def test_validate_config_valid(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# dummy")
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=Mz123",
        cookies_file=cookie_file,
    )
    validate_config(cfg)


def test_validate_config_invalid_page_size(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# dummy")
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=Mz123",
        cookies_file=cookie_file,
        page_size=7,
    )
    with pytest.raises(ParseError, match="page_size"):
        validate_config(cfg)


def test_validate_config_delay_too_small(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# dummy")
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=Mz123",
        cookies_file=cookie_file,
        request_delay=0.1,
    )
    with pytest.raises(ParseError, match="request_delay"):
        validate_config(cfg)


def test_load_config_from_yaml(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# dummy")

    config_path = tmp_path / "config.yaml"
    config_data = {
        "example_url": "https://mp.weixin.qq.com/s/test?__biz=MzABC",
        "cookies_file": str(cookie_file),
        "request_delay": 5.0,
        "max_articles": 50,
        "page_size": 5,
    }
    config_path.write_text(yaml.dump(config_data), encoding="utf-8")

    cfg = load_config(str(config_path))
    assert cfg.example_url == "https://mp.weixin.qq.com/s/test?__biz=MzABC"
    assert cfg.request_delay == 5.0
    assert cfg.max_articles == 50
    assert cfg.page_size == 5


def test_load_config_with_cli_overrides(tmp_path):
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("# dummy")

    config_path = tmp_path / "config.yaml"
    config_data = {
        "example_url": "https://mp.weixin.qq.com/s/test?__biz=MzABC",
        "cookies_file": str(cookie_file),
        "request_delay": 5.0,
    }
    config_path.write_text(yaml.dump(config_data), encoding="utf-8")

    cfg = load_config(str(config_path), {"request_delay": 2.0})
    assert cfg.request_delay == 2.0
    assert cfg.example_url == "https://mp.weixin.qq.com/s/test?__biz=MzABC"


def test_load_config_file_not_found():
    with pytest.raises(FileNotFoundError):
        load_config("/nonexistent/config.yaml")
