from __future__ import annotations

import logging

from tqdm import tqdm

logger = logging.getLogger(__name__)


class ProgressTracker:
    """进度显示封装"""

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self._list_bar: tqdm | None = None
        self._download_bar: tqdm | None = None

    def start_list_phase(self) -> None:
        """开始文章列表抓取阶段"""
        self._list_bar = tqdm(
            desc="抓取文章列表",
            unit="篇",
            unit_scale=False,
            disable=self.verbose,
        )

    def update_list(self, n: int = 1) -> None:
        """更新列表进度"""
        if self._list_bar is not None:
            self._list_bar.update(n)

    def finish_list_phase(self, total: int) -> None:
        """完成列表抓取阶段"""
        if self._list_bar is not None:
            try:
                self._list_bar.total = total
                self._list_bar.refresh()
            except Exception:
                pass
            self._list_bar.close()
            self._list_bar = None

    def start_download_phase(self, total: int) -> None:
        """开始下载文章内容阶段"""
        self._download_bar = tqdm(
            total=total,
            desc="下载文章内容",
            unit="篇",
            disable=self.verbose,
        )

    def update_download(self, n: int = 1) -> None:
        """更新下载进度"""
        if self._download_bar is not None:
            self._download_bar.update(n)

    def finish_download_phase(self) -> None:
        """完成下载阶段"""
        if self._download_bar is not None:
            self._download_bar.close()
            self._download_bar = None

    def log(self, message: str) -> None:
        """输出一条不影响进度条的消息"""
        if self._download_bar is not None:
            self._download_bar.write(message)
        else:
            logger.info(message)
