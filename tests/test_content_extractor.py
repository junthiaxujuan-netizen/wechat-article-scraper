from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup

from wechat_scraper.content_extractor import ArticleContentExtractor
from wechat_scraper.session import WeChatSession

# 直接测试 HTML 处理逻辑，不发起网络请求
FIXTURES = Path(__file__).parent / "fixtures"


def _make_extractor() -> ArticleContentExtractor:
    cfg = type("Config", (), {
        "request_delay": 0,
        "max_retries": 1,
        "retry_backoff": 1,
        "retry_max_delay": 1,
        "request_timeout": 5,
        "user_agent": "",
    })()
    session = WeChatSession(cfg)  # type: ignore
    return ArticleContentExtractor(session)


class TestHtmlCleaning:
    """测试 HTML 清理逻辑（不依赖网络请求）"""

    def _extract_from_html(self, html: str) -> dict:
        """直接模拟 extract 中的关键处理步骤"""
        from wechat_scraper.content_extractor import ArticleContentExtractor
        soup = BeautifulSoup(html, "html.parser")

        extractor = _make_extractor()
        content_div = extractor._find_content_div(soup)
        assert content_div is not None

        title = extractor._extract_title(soup)
        author = extractor._extract_author(soup)
        description = extractor._extract_description(soup)

        extractor._clean_html(content_div, "https://mp.weixin.qq.com/s/test")

        images = extractor._extract_images(content_div)
        html_content = str(content_div)

        return {
            "title": title,
            "author": author,
            "description": description,
            "images": images,
            "html_content": html_content,
        }

    def test_extract_title_from_og(self):
        html = '<html><head><meta property="og:title" content="OG标题" /></head><body><div id="rich_media_content"><p>内容</p></div></body></html>'
        result = self._extract_from_html(html)
        assert result["title"] == "OG标题"

    def test_extract_title_from_h1(self):
        html = '<html><head></head><body><h1 class="rich_media_title">H1标题</h1><div id="rich_media_content"><p>内容</p></div></body></html>'
        result = self._extract_from_html(html)
        assert result["title"] == "H1标题"

    def test_extract_author_from_meta(self):
        html = '<html><head><meta property="og:article:author" content="公众号作者" /></head><body><div id="rich_media_content"><p>内容</p></div></body></html>'
        result = self._extract_from_html(html)
        assert result["author"] == "公众号作者"

    def test_extract_description(self):
        html = '<html><head><meta property="og:description" content="文章摘要内容" /></head><body><div id="rich_media_content"><p>内容</p></div></body></html>'
        result = self._extract_from_html(html)
        assert result["description"] == "文章摘要内容"

    def test_data_src_conversion(self):
        html = """
        <html><body>
        <div id="rich_media_content">
            <img data-src="https://example.com/real.jpg" src="data:image/gif;base64,placeholder" alt="test" />
        </div>
        </body></html>
        """
        result = self._extract_from_html(html)
        assert "data-src" not in result["html_content"]
        assert "https://example.com/real.jpg" in result["html_content"]

    def test_relative_src_fix(self):
        html = """
        <html><body>
        <div id="rich_media_content">
            <img data-src="//example.com/img.jpg" src="data:image/gif;base64,placeholder" />
        </div>
        </body></html>
        """
        result = self._extract_from_html(html)
        assert "https://example.com/img.jpg" in result["html_content"]

    def test_remove_script_and_style(self):
        html = """
        <html><body>
        <div id="rich_media_content">
            <script>alert('xss')</script>
            <style>.css{}</style>
            <p>正文内容</p>
        </div>
        </body></html>
        """
        result = self._extract_from_html(html)
        assert "script" not in result["html_content"]
        assert "正文内容" in result["html_content"]

    def test_remove_rich_media_area_extra(self):
        html = """
        <html><body>
        <div id="rich_media_content">
            <p>正文</p>
            <div class="rich_media_area_extra">
                <p>推荐阅读</p>
            </div>
        </div>
        </body></html>
        """
        result = self._extract_from_html(html)
        assert "推荐阅读" not in result["html_content"]
        assert "正文" in result["html_content"]

    def test_extract_images(self):
        html = """
        <html><body>
        <div id="rich_media_content">
            <img src="https://example.com/img1.jpg" />
            <img src="https://example.com/img2.jpg" />
        </div>
        </body></html>
        """
        result = self._extract_from_html(html)
        assert len(result["images"]) == 2
        assert "img1.jpg" in result["images"][0]
