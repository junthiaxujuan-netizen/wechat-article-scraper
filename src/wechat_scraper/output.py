from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from wechat_scraper.config import Config

logger = logging.getLogger(__name__)


class OutputWriter:
    """组织输出目录并写入文件"""

    def __init__(self, config: Config, account_name: str = ""):
        self.base_dir = config.output_dir.resolve()
        self.account_name = self._sanitize_name(account_name) if account_name else ""
        self.articles_dir = self.base_dir / "articles"
        self.articles_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _sanitize_name(name: str) -> str:
        """清理名称中的非法文件名字符"""
        sanitized = re.sub(r'[\\/:*?"<>|]', "_", name)
        return sanitized.strip().strip(".")

    def write_metadata(self, articles: list[dict[str, Any]]) -> Path:
        """写入全量文章元数据 JSON"""
        metadata = {
            "account_name": self.account_name,
            "scrape_time": datetime.now().isoformat(),
            "total_articles": len(articles),
            "articles": articles,
        }
        path = self.base_dir / "metadata.json"
        path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        logger.info("元数据已写入: %s", path)
        return path

    def _unique_path(self, base_name: str) -> Path:
        """生成不重复的文件路径（标题重复时自动加后缀）"""
        path = self.articles_dir / f"{base_name}.md"
        if not path.exists():
            return path
        for i in range(2, 100):
            path = self.articles_dir / f"{base_name}_{i}.md"
            if not path.exists():
                return path
        return path

    def write_article(
        self,
        article_meta: dict[str, Any],
        content: dict[str, Any],
    ) -> Path:
        """写入单篇文章的 md 文件"""
        title = article_meta.get("title", "无标题")
        safe_name = self._sanitize_name(title)[:80]
        if not safe_name:
            safe_name = article_meta.get("aid", "unknown")
        md_path = self._unique_path(safe_name)

        create_time = article_meta.get("create_time", 0)
        date_str = (
            datetime.fromtimestamp(create_time).strftime("%Y-%m-%d %H:%M:%S")
            if create_time
            else ""
        )

        markdown_content = content.get("markdown_content", "")
        md_body = self._format_markdown(
            title=title,
            author=article_meta.get("author", content.get("author", "")),
            date=date_str,
            url=article_meta.get("link", ""),
            source=self.account_name,
            body=markdown_content,
        )
        md_path.write_text(md_body, encoding="utf-8")
        return md_path

    def _format_markdown(
        self,
        title: str,
        author: str,
        date: str,
        url: str,
        source: str,
        body: str,
    ) -> str:
        """生成含 YAML 头的 Markdown"""
        lines = ["---"]
        lines.append(f"title: \"{title}\"")
        if author:
            lines.append(f"author: \"{author}\"")
        if date:
            lines.append(f"date: {date}")
        if url:
            lines.append(f"url: {url}")
        if source:
            lines.append(f"source: \"{source}\"")
        lines.append("---")
        lines.append("")
        lines.append(f"# {title}")
        lines.append("")
        lines.append(body)
        return "\n".join(lines)
