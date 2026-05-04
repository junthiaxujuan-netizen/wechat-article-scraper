from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from markdownify import markdownify as md

from wechat_scraper.exceptions import ParseError
from wechat_scraper.session import WeChatSession

logger = logging.getLogger(__name__)


class ArticleContentExtractor:
    """抓取并提取单篇文章内容"""

    def __init__(self, session: WeChatSession):
        self.session = session

    def extract(self, article_url: str) -> dict[str, Any]:
        """提取文章内容"""
        response = self.session.request("GET", article_url)
        html = response.text
        soup = BeautifulSoup(html, "html.parser")

        # 提取元数据
        title = self._extract_title(soup)
        author = self._extract_author(soup)
        description = self._extract_description(soup)
        cover_image = self._extract_cover_image(soup)

        # 提取正文
        content_div = self._find_content_div(soup)
        if content_div is None:
            raise ParseError(f"无法找到文章正文内容: {article_url[:60]}...")

        self._clean_html(content_div, article_url)

        html_content = str(content_div)

        # 转 Markdown
        markdown_content = self._to_markdown(html_content, title)

        # 提取所有图片链接
        images = self._extract_images(content_div)

        return {
            "title": title,
            "author": author,
            "description": description,
            "cover_image": cover_image,
            "html_content": html_content,
            "markdown_content": markdown_content,
            "images": images,
        }

    def _extract_title(self, soup: BeautifulSoup) -> str:
        """提取文章标题"""
        # 优先 og:title
        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            return og_title["content"]

        # 其次 h1.rich_media_title
        h1 = soup.find("h1", class_="rich_media_title")
        if h1:
            return h1.get_text(strip=True)

        # 最后 title 标签
        title_tag = soup.find("title")
        if title_tag:
            return title_tag.get_text(strip=True)

        return ""

    def _extract_author(self, soup: BeautifulSoup) -> str | None:
        """提取作者"""
        # 微信公众号文章通常有 js_name 类
        name_span = soup.find("span", class_="rich_media_meta_nickname")
        if name_span:
            return name_span.get_text(strip=True)

        # og:article:author
        og_author = soup.find("meta", property="og:article:author")
        if og_author and og_author.get("content"):
            return og_author["content"]

        return None

    def _extract_description(self, soup: BeautifulSoup) -> str | None:
        """提取摘要/描述"""
        og_desc = soup.find("meta", property="og:description")
        if og_desc and og_desc.get("content"):
            return og_desc["content"]

        description = soup.find("meta", attrs={"name": "description"})
        if description and description.get("content"):
            return description["content"]

        return None

    def _extract_cover_image(self, soup: BeautifulSoup) -> str | None:
        """提取封面图"""
        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            return og_image["content"]
        return None

    def _find_content_div(self, soup: BeautifulSoup) -> Tag | None:
        """定位正文内容 div"""
        content = soup.find("div", id="rich_media_content")
        if content:
            return content

        content = soup.find("div", class_="rich_media_content")
        if content:
            return content

        return None

    def _clean_html(self, content_div: Tag, base_url: str) -> None:
        """清理 HTML：移除干扰元素，修复图片链接"""
        # 移除无用元素
        for selector in ["svg", "script", "style", "noscript"]:
            for tag in content_div.find_all(selector):
                tag.decompose()

        # 移除特定 class 区域
        for cls in ["rich_media_area_extra", "rich_media_area_primary_inner"]:
            for tag in content_div.find_all(class_=cls):
                tag.decompose()

        for tag in content_div.find_all(attrs={"data-vipshare-section": True}):
            tag.decompose()

        # 修复图片：data-src → src
        for img in content_div.find_all("img"):
            data_src = img.get("data-src")
            if data_src:
                img["src"] = data_src
                del img["data-src"]

            # 确保 src 是绝对 URL
            src = img.get("src", "")
            if src and src.startswith("//"):
                img["src"] = "https:" + src
            elif src and not src.startswith("http"):
                img["src"] = urljoin(base_url, src)

            # 清理多余属性
            for attr in list(img.attrs):
                if attr not in ("src", "alt", "width", "height"):
                    del img[attr]

        # 清理链接
        for a in content_div.find_all("a"):
            href = a.get("href", "")
            if href and href.startswith("//"):
                a["href"] = "https:" + href
            # 移除空链接
            if not a.get_text(strip=True):
                a.unwrap()

    def _to_markdown(self, html_content: str, title: str) -> str:
        """将 HTML 转换为 Markdown"""
        body = md(
            html_content,
            heading_style="ATX",
            strip=["script", "style"],
            autolinks=True,
        )

        # 清理多余空行
        body = re.sub(r"\n{3,}", "\n\n", body)
        body = body.strip()

        return body

    def _extract_images(self, content_div: Tag) -> list[str]:
        """提取正文中的所有图片 URL"""
        urls: list[str] = []
        for img in content_div.find_all("img"):
            src = img.get("src", "")
            if src:
                urls.append(src)
        return urls
