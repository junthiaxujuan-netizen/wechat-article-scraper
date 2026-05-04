from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from wechat_scraper.exceptions import ParseError


def extract_biz_from_url(article_url: str, session: requests.Session | None = None) -> str:
    """从公众号文章 URL 中提取 __biz 参数

    支持三种方式（按优先级）：
    1. URL 参数中直接包含 __biz
    2. 访问短链接，从跳转后的 URL 中获取 __biz
    3. 访问短链接，从页面 HTML / JS 变量中提取 __biz
    """
    if not article_url:
        raise ParseError("文章 URL 不能为空")

    # ---------- 方式1：URL 参数 ----------
    parsed = urlparse(article_url)
    params = parse_qs(parsed.query)
    biz_values = params.get("__biz", [])
    if biz_values:
        return _validate_biz(biz_values[0])

    # ---------- 方式2/3：访问页面 ----------
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
    }

    try:
        if session:
            resp = session.get(article_url, headers=headers, allow_redirects=True, timeout=15)
        else:
            resp = requests.get(article_url, headers=headers, allow_redirects=True, timeout=15)
    except requests.RequestException as e:
        raise ParseError(
            f"无法访问文章链接: {e}\n"
            f"建议在浏览器中打开该链接，然后复制地址栏中的完整 URL"
        )

    # 方式2：从跳转后 URL 中提取
    final_url = resp.url
    parsed_final = urlparse(final_url)
    final_params = parse_qs(parsed_final.query)
    if final_params.get("__biz"):
        return _validate_biz(final_params["__biz"][0])

    # 方式3：从页面 HTML 中提取
    biz = _extract_biz_from_html(resp.text)
    if biz:
        return biz

    raise ParseError(
        f"无法从该链接中提取 __biz 参数。\n"
        f"建议在浏览器中打开该文章页面，查看网页源代码（Ctrl+U），\n"
        f"搜索 __biz，找到类似 Mz... 的值，然后用下面的方式来测试：\n\n"
        f"    python -m wechat_scraper --biz MzI5NjExMjEwNg== --cookies cookies.txt --dry-run\n\n"
        f"也可以在浏览器地址栏打开后，复制完整的 URL。"
    )


def _validate_biz(biz: str) -> str:
    """校验 __biz 格式"""
    if not biz.startswith("Mz"):
        raise ParseError(f"__biz 参数格式异常（应以 Mz 开头）: {biz}")
    return biz


def _extract_biz_from_html(html: str) -> str | None:
    """从页面 HTML/JS 中搜索 __biz 值"""
    # 方式1：JS 变量 var __biz = "Mz..."
    match = re.search(r'__biz\s*[=:]\s*["\'](Mz[^"\']+)["\']', html)
    if match:
        return _validate_biz(match.group(1))

    # 方式2：JSON 中的 "biz": "Mz..." 或 JS 中的 biz: "Mz..." / var biz = "Mz..."
    match = re.search(r'(?:["\']biz["\']|\bbiz\b)\s*[=:]\s*["\'](Mz[^"\']+)["\']', html)
    if match:
        return _validate_biz(match.group(1))

    # 方式3：meta 标签或 data 属性
    soup = BeautifulSoup(html, "html.parser")
    meta = soup.find("meta", attrs={"name": "__biz"}) or soup.find("meta", attrs={"name": "biz"})
    if meta and meta.get("content"):
        return _validate_biz(meta["content"])

    # 方式4：URL 中的 __biz= 参数（如 http://mp.weixin.qq.com/s?__biz=Mz...）
    match = re.search(r'__biz=([A-Za-z0-9+/=]{20,})', html)
    if match:
        return _validate_biz(match.group(1))

    return None
