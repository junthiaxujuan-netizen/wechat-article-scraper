from __future__ import annotations

import logging
import re
import time
from typing import Any, Generator
from urllib.parse import parse_qs, unquote, urlparse

import requests

from wechat_scraper.config import Config
from wechat_scraper.exceptions import APIError, CookieError
from wechat_scraper.session import WeChatSession

logger = logging.getLogger(__name__)

PROFILE_EXT_URL = "https://mp.weixin.qq.com/mp/profile_ext"


def verify_auth(session: WeChatSession, biz: str) -> bool:
    """验证 Cookie 和 __biz 是否有效"""
    params = {
        "action": "home",
        "__biz": biz,
        "offset": 0,
        "count": 1,
        "f": "json",
    }
    try:
        response = session.request("GET", PROFILE_EXT_URL, params=params)
        data = response.json()

        base_resp = data.get("base_resp", {})
        ret = base_resp.get("ret", -1)

        if ret == 0:
            logger.info("认证验证通过，公众号: %s", data.get("nickname", "未知"))
            return True

        if ret == 200013:
            raise CookieError(
                "Cookie 已失效或 __biz 不正确，请重新导出 Cookie\n"
                "操作步骤: 打开浏览器访问 mp.weixin.qq.com → F12 → Application → Cookies → Export"
            )

        raise APIError(
            f"API 验证失败 (ret={ret}): {base_resp.get('errmsg', '未知错误')}",
            response_body=data.get("errmsg", ""),
        )
    except CookieError:
        raise
    except Exception as e:
        logger.error("认证验证异常: %s", e)
        return False


def fetch_article_list_via_api(
    session: WeChatSession, biz: str, config: Config
) -> Generator[dict[str, Any], None, None]:
    """通过 profile_ext API 分页抓取文章列表"""
    offset = 0
    count = config.page_size
    total_fetched = 0

    while True:
        params = {
            "action": "home",
            "__biz": biz,
            "offset": offset,
            "count": count,
            "f": "json",
        }

        logger.debug("请求 offset=%d, count=%d", offset, count)

        try:
            response = session.request("GET", PROFILE_EXT_URL, params=params)
            data = response.json()
        except Exception as e:
            logger.error("抓取文章列表失败 (offset=%d): %s", offset, e)
            break

        base_resp = data.get("base_resp", {})
        ret = base_resp.get("ret", -1)

        if ret != 0:
            errmsg = base_resp.get("errmsg", "未知错误")
            logger.error("API 返回错误 (offset=%d): ret=%d, msg=%s", offset, ret, errmsg)
            break

        appmsg_list = data.get("appmsg_list", [])
        if not appmsg_list:
            logger.info("offset=%d 无更多文章", offset)
            break

        for article in appmsg_list:
            yield {
                "aid": article.get("aid", ""),
                "title": article.get("title", ""),
                "digest": article.get("digest", ""),
                "create_time": article.get("create_time", 0),
                "cover": article.get("cover", ""),
                "link": article.get("link", ""),
                "idx": article.get("idx", 0),
            }
            total_fetched += 1

        if not data.get("can_msg_continue"):
            logger.info("文章列表已全部抓取完毕（共 %d 篇）", total_fetched)
            break

        offset = data.get("next_offset", offset + count)

        if config.max_articles and total_fetched >= config.max_articles:
            logger.info("已达最大文章数限制 (%d)", config.max_articles)
            break


def fetch_article_list_via_navigation(
    example_url: str, config: Config, session: requests.Session | None = None
) -> Generator[dict[str, Any], None, None]:
    """通过文章页面的上一篇/下一篇链接遍历所有文章（无需认证）"""
    if not session:
        session = requests.Session()
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        })

    # 第一步：从示例文章出发，找到最新文章
    newest_url = _find_newest_article(session, example_url)
    logger.info("最新文章: %s", newest_url)

    # 第二步：从最新文章开始，通过 pre_article_link 回溯所有文章
    seen_urls: set[str] = set()
    url = newest_url
    total = 0

    while url and url not in seen_urls:
        seen_urls.add(url)

        try:
            resp = session.get(url, timeout=config.request_timeout)
            resp.encoding = "utf-8"
            html = resp.text
        except Exception as e:
            logger.error("请求文章页面失败: %s", e)
            break

        article = _parse_article_from_page(url, html)
        if article:
            total += 1
            yield article

        if config.max_articles and total >= config.max_articles:
            logger.info("已达最大文章数限制 (%d)", config.max_articles)
            break

        # 找 pre_article_link（上一篇，即更早的文章）
        url = _extract_pre_article_link(html, url)

        if url:
            time.sleep(config.request_delay)

    logger.info("文章导航结束，共发现 %d 篇文章", total)


def _find_newest_article(session: requests.Session, start_url: str) -> str:
    """从起始文章出发，找到最新的一篇"""
    url = start_url
    last_url = url

    for _ in range(50):  # 最多找 50 步
        try:
            resp = session.get(url, timeout=15)
            resp.encoding = "utf-8"
        except Exception:
            break

        next_url = _extract_next_article_link(resp.text, url)
        if not next_url or next_url == url:
            break

        last_url = url
        url = next_url
        time.sleep(1)

    # 如果一步都没走，说明 start_url 就是最新的
    # 如果走了一步，last_url 是最新的前一篇文章，url 是最新
    # We want the actual newest
    return url


def _extract_next_article_link(html: str, current_url: str) -> str | None:
    """从页面中提取 next_article_link"""
    return _extract_nav_link(html, current_url, "next_article_link")


def _extract_pre_article_link(html: str, current_url: str) -> str | None:
    """从页面中提取 pre_article_link"""
    return _extract_nav_link(html, current_url, "pre_article_link")


def _extract_nav_link(html: str, current_url: str, link_name: str) -> str | None:
    """从 HTML 中提取导航链接"""
    # 匹配各种格式: "pre_article_link": "url" 或 pre_article_link: 'url'
    patterns = [
        rf'{link_name}\s*:\s*["\']([^"\']+)["\']',
        rf'["\']{link_name}["\']\s*:\s*["\']([^"\']+)["\']',
    ]

    for pat in patterns:
        m = re.search(pat, html)
        if m:
            raw_url = m.group(1)
            # 清理转义字符
            raw_url = raw_url.replace("\\x26amp;", "&").replace("&amp;", "&")
            raw_url = raw_url.replace("\\x26", "&").replace("\\x", "%")
            try:
                raw_url = unquote(raw_url)
            except Exception:
                pass
            if not raw_url.startswith("http"):
                raw_url = "https://mp.weixin.qq.com" + raw_url
            return raw_url

    return None


def _parse_article_from_page(url: str, html: str) -> dict[str, Any] | None:
    """从文章页面中提取文章元数据"""
    title = ""
    for pat in [
        r'var msg_title = "([^"]+)"',
        r'var msg_title\s*=\s*["\']([^"\']+)["\']',
        r'<h[12][^>]*class="rich_media_title[^>]*>(.*?)</h[12]>',
        r'<title>([^<]+)</title>',
    ]:
        m = re.search(pat, html)
        if m:
            title = m.group(1).strip()
            # 清理 HTML 标签
            title = re.sub(r'<[^>]+>', '', title)
            if title:
                break

    # 提取 mid, idx, sn 等
    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    mid = params.get("mid", [""])[0]
    idx = int(params.get("idx", [1])[0])
    sn = params.get("sn", [""])[0]
    biz = params.get("__biz", [""])[0]

    # 提取创建时间
    create_time = 0
    m = re.search(r'var ct\s*=\s*["\']?(\d+)["\']?', html)
    if m:
        create_time = int(m.group(1))

    # 提取封面图
    cover = ""
    m = re.search(r'var msg_cdn_url\s*=\s*["\']([^"\']+)["\']', html)
    if m:
        cover = m.group(1)

    # 提取摘要
    digest = ""
    for pat in [
        r'var msg_desc\s*=\s*["\']([^"\']+)["\']',
        r'var msg_desc = "([^"]+)"',
    ]:
        m = re.search(pat, html)
        if m:
            digest = m.group(1)
            break

    aid = f"{mid}_{idx}" if mid else url.split("/")[-1][:20]

    if not title:
        return None

    return {
        "aid": aid,
        "title": title,
        "digest": digest,
        "create_time": create_time,
        "cover": cover,
        "link": url,
        "mid": mid,
        "idx": idx,
        "sn": sn,
        "biz": biz,
    }
