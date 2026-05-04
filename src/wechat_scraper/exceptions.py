class WeChatScraperError(Exception):
    """工具基础异常"""


class CookieError(WeChatScraperError):
    """Cookie 缺失、过期或无效"""


class APIError(WeChatScraperError):
    """微信 API 返回错误"""

    def __init__(self, message: str, status_code: int | None = None, response_body: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class NetworkError(WeChatScraperError):
    """网络层面的故障（超时、DNS、连接拒绝）"""


class RateLimitError(WeChatScraperError):
    """HTTP 429 限流"""

    def __init__(self, message: str = "请求频率过高，已被限流", retry_after: int | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class ParseError(WeChatScraperError):
    """解析失败（JSON、HTML、URL 参数）"""


class ResumeError(WeChatScraperError):
    """断点续传状态文件损坏或不一致"""
