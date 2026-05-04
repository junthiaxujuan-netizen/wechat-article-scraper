from __future__ import annotations

import logging
import random
import ssl
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from wechat_scraper.config import Config
from wechat_scraper.exceptions import APIError, CookieError, NetworkError, RateLimitError

logger = logging.getLogger(__name__)

# 关键 Cookie 名称
CRITICAL_COOKIES = ["rewardsn", "wxtokenkey", "slave_user", "slave_sid"]

# 默认请求头
DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://mp.weixin.qq.com/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


class SSLAdapter(HTTPAdapter):
    """处理 Windows SSL 兼容性问题的适配器"""

    def init_poolmanager(self, *args: object, **kwargs: object) -> None:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        if hasattr(ssl, "OP_IGNORE_UNEXPECTED_EOF"):
            ctx.options |= ssl.OP_IGNORE_UNEXPECTED_EOF
        kwargs["ssl_context"] = ctx
        super().init_poolmanager(*args, **kwargs)  # type: ignore


class WeChatSession:
    """管理 HTTP 会话、Cookie 加载、重试与限速"""

    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()
        self._last_request_time: float = 0.0
        self._setup_session()

    def _setup_session(self) -> None:
        """配置 Session 的请求头和重试策略"""
        headers = dict(DEFAULT_HEADERS)
        if self.config.user_agent:
            headers["User-Agent"] = self.config.user_agent
        self.session.headers.update(headers)

        # SSL 兼容性适配（解决 Windows 上的 SSLEOFError）
        ssl_adapter = SSLAdapter()
        self.session.mount("https://mp.weixin.qq.com", ssl_adapter)

        # 标准重试策略（连接/读取超时、5xx）
        retry_strategy = Retry(
            total=self.config.max_retries,
            backoff_factor=self.config.retry_backoff,
            backoff_max=self.config.retry_max_delay,
            status_forcelist=[500, 502, 503, 504],
            allowed_methods=["GET"],
            raise_on_status=False,
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("https://", adapter)
        self.session.mount("http://", adapter)

    def load_cookies(self, path: Path) -> int:
        """从 Cookie 文件加载 Cookie（自动识别 JSON 或 Netscape 格式）"""
        if not path.exists():
            raise CookieError(f"Cookie 文件不存在: {path}")

        content = path.read_text(encoding="utf-8").strip()
        if not content:
            raise CookieError("Cookie 文件为空")

        loaded_count = 0
        mp_cookie_count = 0
        now = time.time()
        found_critical: set[str] = set()

        # 自动判断格式：以 [ 开头则是 JSON
        if content.startswith("["):
            loaded_count = self._load_cookies_json(content, now, found_critical)
        else:
            loaded_count = self._load_cookies_netscape(content, now, found_critical)

        if loaded_count == 0:
            raise CookieError(
                "Cookie 文件为空或格式不正确。\n"
                "请用 Cookie-Editor 导出，选择 JSON 格式即可。"
            )

        # 按 domain 统计 mp.weixin.qq.com 的 cookie 数
        for cookie in self.session.cookies:
            if "mp.weixin.qq.com" in cookie.domain:
                mp_cookie_count += 1
                if cookie.name in CRITICAL_COOKIES:
                    found_critical.add(cookie.name)

        if mp_cookie_count == 0:
            raise CookieError(
                "未找到 mp.weixin.qq.com 域名的 Cookie，"
                "请确保访问 https://mp.weixin.qq.com/ 后再导出 Cookie"
            )

        missing = set(CRITICAL_COOKIES) - found_critical
        if missing:
            logger.warning("缺少部分关键 Cookie: %s", ", ".join(missing))

        logger.info(
            "成功加载 %d 个 Cookie（其中 mp.weixin.qq.com 域 %d 个）",
            loaded_count,
            mp_cookie_count,
        )
        return loaded_count

    def _load_cookies_json(
        self, content: str, now: float, found_critical: set[str]
    ) -> int:
        """解析 JSON 格式 Cookie"""
        import json

        try:
            cookies = json.loads(content)
        except json.JSONDecodeError as e:
            raise CookieError(f"JSON 格式解析失败: {e}")

        if not isinstance(cookies, list):
            raise CookieError("JSON Cookie 应为数组格式 [...]")

        count = 0
        for item in cookies:
            if not isinstance(item, dict):
                continue
            name = item.get("name", "")
            value = item.get("value", "")
            domain = item.get("domain", "")
            path = item.get("path", "/")
            secure = item.get("secure", False)
            # Cookie-Editor 用 expirationDate，Chrome 可能用 expiry
            expiry = item.get("expirationDate") or item.get("expiry") or 0

            if not name or not domain:
                continue

            # 检查过期
            try:
                expiry_ts = int(expiry)
            except (ValueError, TypeError):
                expiry_ts = 0
            if expiry_ts > 0 and expiry_ts < now:
                continue

            self.session.cookies.set(
                name=name,
                value=value,
                domain=domain,
                path=path,
                secure=bool(secure),
            )
            count += 1

            if "mp.weixin.qq.com" in domain and name in CRITICAL_COOKIES:
                found_critical.add(name)

        return count

    def _load_cookies_netscape(
        self, content: str, now: float, found_critical: set[str]
    ) -> int:
        """解析 Netscape 格式 Cookie"""
        lines = content.splitlines()
        count = 0

        for line in lines:
            line = line.strip()
            if not line or line.startswith("#"):
                continue

            parts = line.split("\t")
            if len(parts) < 7:
                continue

            domain, _, path_str, secure_flag, expiry_str, name, value = parts[:7]

            try:
                expiry = int(expiry_str)
            except ValueError:
                expiry = 0

            if expiry > 0 and expiry < now:
                continue

            self.session.cookies.set(
                name=name,
                value=value,
                domain=domain,
                path=path_str,
                secure=(secure_flag.upper() == "TRUE"),
            )
            count += 1

            if "mp.weixin.qq.com" in domain and name in CRITICAL_COOKIES:
                found_critical.add(name)

        return count

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        """带限速和重试的请求方法"""
        self._apply_rate_limit()

        timeout = kwargs.pop("timeout", self.config.request_timeout)

        for attempt in range(self.config.max_retries + 1):
            try:
                response = self.session.request(
                    method, url, timeout=timeout, **kwargs
                )

                if response.status_code == 429:
                    retry_after = self._parse_retry_after(response)
                    if attempt < self.config.max_retries:
                        wait = min(retry_after, 120 * (2 ** attempt))
                        logger.warning(
                            "触发限流(429)，等待 %ds 后重试 (%d/%d)",
                            wait, attempt + 1, self.config.max_retries,
                        )
                        time.sleep(wait)
                        continue
                    raise RateLimitError(retry_after=retry_after)

                if 400 <= response.status_code < 500:
                    raise APIError(
                        f"请求失败 (HTTP {response.status_code})",
                        status_code=response.status_code,
                        response_body=response.text[:500],
                    )

                if response.status_code >= 500 and attempt < self.config.max_retries:
                    wait = self._backoff_delay(attempt)
                    logger.warning(
                        "服务器错误 (%d)，等待 %.1fs 后重试 (%d/%d)",
                        response.status_code, wait, attempt + 1, self.config.max_retries,
                    )
                    time.sleep(wait)
                    continue

                response.raise_for_status()
                self._last_request_time = time.time()
                return response

            except (requests.ConnectionError, requests.Timeout) as e:
                if attempt < self.config.max_retries:
                    wait = self._backoff_delay(attempt)
                    logger.warning(
                        "网络错误: %s，等待 %.1fs 后重试 (%d/%d)",
                        str(e), wait, attempt + 1, self.config.max_retries,
                    )
                    time.sleep(wait)
                    continue
                raise NetworkError(f"网络请求失败: {e}") from e

        raise NetworkError(f"请求已达最大重试次数 ({self.config.max_retries})")

    def _apply_rate_limit(self) -> None:
        """在请求之间应用限速（含 jitter）"""
        if self._last_request_time == 0:
            return

        elapsed = time.time() - self._last_request_time
        delay = self.config.request_delay
        if elapsed < delay:
            jitter = delay * random.uniform(-0.2, 0.2)
            sleep_time = delay - elapsed + jitter
            if sleep_time > 0:
                time.sleep(sleep_time)

    def _backoff_delay(self, attempt: int) -> float:
        """计算指数退避延迟"""
        delay = self.config.request_delay * (self.config.retry_backoff ** attempt)
        return min(delay, self.config.retry_max_delay)

    @staticmethod
    def _parse_retry_after(response: requests.Response) -> int:
        """从 429 响应中解析 Retry-After 头"""
        retry_after = response.headers.get("Retry-After", "30")
        try:
            return int(retry_after)
        except ValueError:
            return 30
