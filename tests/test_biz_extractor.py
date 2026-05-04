from __future__ import annotations

import pytest

from wechat_scraper.biz_extractor import extract_biz_from_url
from wechat_scraper.exceptions import ParseError


def test_extract_biz_standard_url():
    url = "https://mp.weixin.qq.com/s/xxx?__biz=MzABC123&mid=123&idx=1&sn=abc"
    assert extract_biz_from_url(url) == "MzABC123"


def test_extract_biz_no_path():
    url = "https://mp.weixin.qq.com/s?__biz=MzXYZ789&mid=456"
    assert extract_biz_from_url(url) == "MzXYZ789"


def test_extract_biz_missing_param():
    url = "https://mp.weixin.qq.com/s/xxx?mid=123&idx=1"
    with pytest.raises(ParseError, match="__biz"):
        extract_biz_from_url(url)


def test_extract_biz_empty_url():
    with pytest.raises(ParseError, match="不能为空"):
        extract_biz_from_url("")


def test_extract_biz_invalid_prefix():
    url = "https://mp.weixin.qq.com/s/xxx?__biz=Abc123"
    with pytest.raises(ParseError, match="Mz"):
        extract_biz_from_url(url)
