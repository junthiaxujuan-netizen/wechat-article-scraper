from __future__ import annotations

import json
from pathlib import Path

from wechat_scraper.config import Config
from wechat_scraper.output import OutputWriter

FIXTURES = Path(__file__).parent / "fixtures"


def _sample_article_meta() -> dict:
    return {
        "aid": "2651356061_1",
        "title": "测试文章标题",
        "digest": "文章摘要",
        "create_time": 1700000000,
        "cover": "https://mmbiz.qpic.cn/cover1",
        "link": "https://mp.weixin.qq.com/s/test_article_1",
        "idx": 1,
    }


def _sample_content() -> dict:
    return {
        "title": "测试文章标题",
        "author": "测试公众号",
        "description": "文章描述",
        "cover_image": "https://mmbiz.qpic.cn/cover",
        "html_content": "<p>正文内容</p>",
        "markdown_content": "正文内容",
        "images": ["https://mmbiz.qpic.cn/img1"],
    }


def test_write_article(tmp_path):
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=MzTest",
        cookies_file=tmp_path / "cookies.txt",
        output_dir=tmp_path,
    )
    writer = OutputWriter(cfg, account_name="测试公众号")
    md_path, json_path = writer.write_article(
        _sample_article_meta(), _sample_content()
    )

    assert md_path.exists()
    assert json_path.exists()

    md_content = md_path.read_text(encoding="utf-8")
    assert "测试文章标题" in md_content
    assert "正文内容" in md_content
    assert "测试公众号" in md_content
    assert "---" in md_content

    json_content = json.loads(json_path.read_text(encoding="utf-8"))
    assert json_content["aid"] == "2651356061_1"
    assert json_content["title"] == "测试文章标题"


def test_write_metadata(tmp_path):
    cfg = Config(
        example_url="https://mp.weixin.qq.com/s/test?__biz=MzTest",
        cookies_file=tmp_path / "cookies.txt",
        output_dir=tmp_path,
    )
    writer = OutputWriter(cfg, account_name="测试公众号")
    articles = [_sample_article_meta()]
    meta_path = writer.write_metadata(articles)

    assert meta_path.exists()
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    assert data["total_articles"] == 1
    assert data["account_name"] == "测试公众号"
    assert len(data["articles"]) == 1


def test_sanitize_name():
    writer = OutputWriter(
        Config(example_url="x", output_dir=Path("/tmp")),
        account_name="",
    )
    assert writer._sanitize_name("测试:公众号") == "测试_公众号"
    assert writer._sanitize_name("正常名称") == "正常名称"
    assert writer._sanitize_name("a|b:c*d?e") == "a_b_c_d_e"
