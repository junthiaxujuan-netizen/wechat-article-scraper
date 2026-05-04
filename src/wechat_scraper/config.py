from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from wechat_scraper.exceptions import ParseError

logger = logging.getLogger(__name__)


@dataclass
class Config:
    """应用配置"""
    output_dir: Path = Path("./output")
    cookies_file: Path | None = None
    example_url: str = ""
    biz: str = ""
    request_delay: float = 3.0
    max_retries: int = 5
    retry_backoff: float = 2.0
    retry_max_delay: float = 60.0
    request_timeout: float = 30.0
    page_size: int = 10
    max_articles: int | None = None
    resume: bool = True
    user_agent: str = ""
    verbose: bool = False

    def __post_init__(self):
        if isinstance(self.output_dir, str):
            self.output_dir = Path(self.output_dir)
        if isinstance(self.cookies_file, str):
            self.cookies_file = Path(self.cookies_file) if self.cookies_file else None


def load_config(config_path: str | None = None, cli_overrides: dict[str, Any] | None = None) -> Config:
    """加载配置：先加载 YAML 文件（如有），再用 CLI 参数覆盖"""
    cfg = Config()

    if config_path:
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if data:
            _apply_dict(cfg, data)

    if cli_overrides:
        _apply_dict(cfg, cli_overrides)

    validate_config(cfg)
    return cfg


def _apply_dict(cfg: Config, data: dict[str, Any]) -> None:
    """将字典中的非 None 值应用到 Config 对象"""
    for key, value in data.items():
        if value is not None and hasattr(cfg, key):
            # 特殊处理路径字段
            if key in ("cookies_file", "output_dir") and isinstance(value, str):
                value = Path(value)
            setattr(cfg, key, value)


def validate_config(cfg: Config) -> None:
    """验证配置有效性"""
    errors: list[str] = []

    if not cfg.example_url and not cfg.biz:
        errors.append("请提供 example_url 或 biz 参数（二选一）")

    if not cfg.cookies_file:
        logger.info("未提供 Cookie 文件，将使用文章导航模式（无需认证）")
    elif not cfg.cookies_file.exists():
        errors.append(f"Cookie 文件不存在: {cfg.cookies_file}")

    if cfg.page_size not in (1, 2, 3, 4, 5, 10):
        errors.append("page_size 仅支持 1、2、3、4、5、10")

    if cfg.request_delay < 0.5:
        errors.append("request_delay 不应小于 0.5 秒")

    if cfg.max_articles is not None and cfg.max_articles < 1:
        errors.append("max_articles 必须大于 0")

    try:
        _ = cfg.output_dir
    except Exception as e:
        errors.append(f"output_dir 无效: {e}")

    if errors:
        raise ParseError("配置校验失败:\n" + "\n".join(f"  - {e}" for e in errors))
