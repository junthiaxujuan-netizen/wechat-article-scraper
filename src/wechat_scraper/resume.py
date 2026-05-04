from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from wechat_scraper.exceptions import ResumeError

logger = logging.getLogger(__name__)

STATE_FILE_NAME = ".scrape_state.json"


class ResumeManager:
    """管理断点续传状态（保证原子写入）"""

    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.state_file = state_dir / STATE_FILE_NAME
        self._state: dict[str, Any] = self._load_or_init()

    def _load_or_init(self) -> dict[str, Any]:
        """加载已有状态或初始化为空状态"""
        if not self.state_file.exists():
            return self._new_state()

        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            required = ["version", "biz", "article_ids", "completed_ids", "failed_ids"]
            if not all(k in data for k in required):
                raise ResumeError("状态文件缺少必要字段，将重新开始")
            logger.info(
                "发现上次抓取状态: 已发现 %d 篇，已完成 %d 篇，失败 %d 篇",
                len(data["article_ids"]),
                len(data["completed_ids"]),
                len(data["failed_ids"]),
            )
            return data
        except (json.JSONDecodeError, ResumeError) as e:
            logger.warning("状态文件读取失败 (%s)，将重新开始", e)
            return self._new_state()

    def _new_state(self) -> dict[str, Any]:
        return {
            "version": 1,
            "biz": "",
            "offset": 0,
            "total_fetched": 0,
            "article_ids": [],
            "completed_ids": [],
            "failed_ids": [],
            "last_updated": "",
            "is_complete": False,
        }

    def save_state(self) -> None:
        """原子写入状态文件（先写 tmp 再 rename）"""
        self._state["last_updated"] = datetime.now(timezone.utc).isoformat()

        self.state_dir.mkdir(parents=True, exist_ok=True)

        fd, tmp_path = tempfile.mkstemp(
            suffix=".tmp",
            prefix=f".{STATE_FILE_NAME}.",
            dir=self.state_dir,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.state_file)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise

    def init_for_account(self, biz: str) -> None:
        """初始化一个新的抓取任务"""
        if not self._state["is_complete"] and self._state.get("biz") == biz:
            return
        self._state = self._new_state()
        self._state["biz"] = biz
        self.save_state()

    def update_after_list_fetch(self, article_ids: list[str]) -> None:
        """更新抓取到的文章 ID 列表"""
        self._state["article_ids"] = article_ids
        self._state["total_fetched"] = len(article_ids)
        self.save_state()

    def mark_completed(self, aid: str) -> None:
        """标记某篇文章已成功下载"""
        if aid not in self._state["completed_ids"]:
            self._state["completed_ids"].append(aid)
        self._state["failed_ids"] = [f for f in self._state["failed_ids"] if f != aid]
        self.save_state()

    def mark_failed(self, aid: str) -> None:
        """标记某篇文章下载失败"""
        if aid not in self._state["failed_ids"]:
            self._state["failed_ids"].append(aid)
        self._state["completed_ids"] = [c for c in self._state["completed_ids"] if c != aid]
        self.save_state()

    def get_remaining_ids(self) -> list[str]:
        """获取尚未完成的文章 ID"""
        done = set(self._state["completed_ids"]) | set(self._state["failed_ids"])
        return [aid for aid in self._state["article_ids"] if aid not in done]

    def is_resumable(self) -> bool:
        """检查是否有可恢复的未完成任务"""
        return (
            not self._state["is_complete"]
            and len(self._state["article_ids"]) > 0
            and len(self.get_remaining_ids()) > 0
        )

    def mark_complete(self) -> None:
        """标记整个任务完成"""
        self._state["is_complete"] = True
        self.save_state()

    def get_stats(self) -> dict[str, Any]:
        """获取当前状态统计"""
        return {
            "total": len(self._state["article_ids"]),
            "completed": len(self._state["completed_ids"]),
            "failed": len(self._state["failed_ids"]),
            "remaining": len(self.get_remaining_ids()),
            "is_complete": self._state["is_complete"],
        }
