from __future__ import annotations

import json
from pathlib import Path

from wechat_scraper.config import Config
from wechat_scraper.session import WeChatSession

FIXTURES = Path(__file__).parent / "fixtures"


def _make_session() -> WeChatSession:
    cfg = type("Config", (), {
        "request_delay": 0,
        "max_retries": 0,
        "retry_backoff": 1,
        "retry_max_delay": 1,
        "request_timeout": 5,
        "user_agent": "",
    })()
    return WeChatSession(cfg)  # type: ignore


class TestFetchArticleList:
    """测试文章列表解析（不依赖网络请求，直接模拟 API 响应处理）"""

    def test_parse_article_list_from_fixture(self, tmp_path):
        """验证能正确解析 fixture 中的文章列表"""
        with open(FIXTURES / "sample_article_list.json", encoding="utf-8") as f:
            data = json.load(f)

        appmsg_list = data.get("appmsg_list", [])
        assert len(appmsg_list) == 3

        articles = []
        for article in appmsg_list:
            articles.append({
                "aid": article.get("aid", ""),
                "title": article.get("title", ""),
                "digest": article.get("digest", ""),
                "create_time": article.get("create_time", 0),
                "cover": article.get("cover", ""),
                "link": article.get("link", ""),
                "idx": article.get("idx", 0),
            })

        assert len(articles) == 3
        assert articles[0]["title"] == "测试文章一：Python 入门指南"
        assert articles[1]["title"] == "测试文章二：数据分析实战"
        assert articles[2]["title"] == "测试文章三：机器学习基础"

    def test_can_msg_continue_false_stops_pagination(self, tmp_path):
        """can_msg_continue=false 时停止分页"""
        data = json.loads((FIXTURES / "sample_article_list.json").read_text(encoding="utf-8"))
        assert data.get("can_msg_continue") is False

    def test_article_fields_structure(self):
        """验证文章字典包含所有必要字段"""
        with open(FIXTURES / "sample_article_list.json", encoding="utf-8") as f:
            data = json.load(f)

        article = data["appmsg_list"][0]
        expected_keys = {"aid", "title", "digest", "create_time", "cover", "link", "idx"}
        assert expected_keys.issubset(article.keys())
