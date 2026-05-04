from __future__ import annotations

import logging
import signal
import sys
import time
from pathlib import Path
from typing import Any

import click

from wechat_scraper import __version__
from wechat_scraper.article_list import (
    fetch_article_list_via_api,
    fetch_article_list_via_navigation,
    verify_auth,
)
from wechat_scraper.biz_extractor import extract_biz_from_url
from wechat_scraper.config import Config, load_config
from wechat_scraper.content_extractor import ArticleContentExtractor
from wechat_scraper.exceptions import APIError, CookieError, ParseError, WeChatScraperError
from wechat_scraper.output import OutputWriter
from wechat_scraper.progress import ProgressTracker
from wechat_scraper.resume import ResumeManager
from wechat_scraper.session import WeChatSession

logger = logging.getLogger(__name__)

_current_resume: ResumeManager | None = None


def _signal_handler(signum: int, frame: Any) -> None:
    click.echo("\n\n收到中断信号，正在保存状态...")
    if _current_resume:
        _current_resume.save_state()
    click.echo("状态已保存，下次运行将自动恢复。")
    sys.exit(130)


def _setup_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
    )


@click.command()
@click.option("-c", "--config", "config_path", help="YAML 配置文件路径")
@click.option("-u", "--example-url", help="公众号任意一篇文章的 URL（用于提取 __biz 或导航）")
@click.option("--biz", help="直接指定 __biz 参数")
@click.option("--cookies", "cookies_file", type=click.Path(exists=True), help="Cookie 文件路径（可选，提供后可启用 API 模式）")
@click.option("--use-api", is_flag=True, default=False, help="强制使用 API 模式（需要 Cookie）")
@click.option("-o", "--output-dir", default=None, help="输出目录")
@click.option("--delay", type=float, default=None, help="请求间隔（秒）")
@click.option("--max-articles", type=int, default=None, help="最大抓取文章数")
@click.option("--no-resume", is_flag=True, default=False, help="禁用断点续传")
@click.option("--list-only", is_flag=True, default=False, help="仅抓取文章列表，不下载正文")
@click.option("--dry-run", is_flag=True, default=False, help="验证配置后退出")
@click.option("-v", "--verbose", is_flag=True, default=False, help="详细输出")
@click.option("--version", is_flag=True, is_eager=True, help="显示版本号")
def main(
    config_path: str | None,
    example_url: str | None,
    biz: str | None,
    cookies_file: str | None,
    use_api: bool,
    output_dir: str | None,
    delay: float | None,
    max_articles: int | None,
    no_resume: bool,
    list_only: bool,
    dry_run: bool,
    verbose: bool,
    version: bool,
) -> None:
    """批量抓取微信公众号历史文章"""
    if version:
        click.echo(f"wechat-scraper v{__version__}")
        return

    _setup_logging(verbose)

    cli_overrides: dict[str, Any] = {}
    if example_url:
        cli_overrides["example_url"] = example_url
    if biz:
        cli_overrides["biz"] = biz
    if cookies_file:
        cli_overrides["cookies_file"] = Path(cookies_file)
    if output_dir:
        cli_overrides["output_dir"] = Path(output_dir)
    if delay is not None:
        cli_overrides["request_delay"] = delay
    if max_articles is not None:
        cli_overrides["max_articles"] = max_articles
    if no_resume:
        cli_overrides["resume"] = False
    cli_overrides["verbose"] = verbose

    try:
        cfg = load_config(config_path, cli_overrides)
    except (FileNotFoundError, ParseError) as e:
        click.echo(f"配置错误: {e}", err=True)
        sys.exit(1)

    signal.signal(signal.SIGINT, _signal_handler)

    click.echo(f"微信公众号文章抓取工具 v{__version__}")
    click.echo("-" * 50)

    # 决定使用哪种模式
    have_cookies = cfg.cookies_file and cfg.cookies_file.exists()
    use_navigation = not have_cookies and not use_api

    if use_navigation:
        click.echo("模式: 文章导航（无需 Cookie）")
    else:
        click.echo("模式: API 抓取（需要有效 Cookie）")

    # 初始化 Session
    session = WeChatSession(cfg)

    # 加载 Cookie（如果有）
    if have_cookies:
        try:
            count = session.load_cookies(cfg.cookies_file)
            click.echo(f"已加载 {count} 个 Cookie")
        except CookieError as e:
            if use_api:
                click.echo(f"Cookie 错误: {e}", err=True)
                sys.exit(1)
            else:
                click.echo(f"Cookie 加载失败: {e}，将使用导航模式")
                use_navigation = True

    # 提取 __biz
    biz_value = getattr(cfg, "biz", "") or ""

    if not biz_value and cfg.example_url:
        try:
            biz_value = extract_biz_from_url(cfg.example_url, session.session if not use_navigation else None)
            click.echo(f"__biz: {biz_value}")
        except ParseError:
            if use_navigation:
                click.echo("注意: 无法提取 __biz，导航模式不需要此参数")
            else:
                click.echo("URL 解析错误，请提供正确的文章 URL", err=True)
                sys.exit(1)

    # 验证认证（仅 API 模式）
    if not use_navigation:
        click.echo("正在验证认证...")
        try:
            if not verify_auth(session, biz_value):
                click.echo("认证验证失败，将切换到导航模式", err=True)
                use_navigation = True
            else:
                click.echo("认证验证通过")
        except (CookieError, APIError) as e:
            if use_api:
                click.echo(f"认证失败: {e}", err=True)
                sys.exit(1)
            else:
                click.echo(f"认证失败: {e}，将使用导航模式", err=True)
                use_navigation = True

    if dry_run:
        click.echo(f"\n模式: {'导航' if use_navigation else 'API'}")
        click.echo("配置正确，未执行任何抓取（--dry-run）")
        return

    # 创建输出目录
    cfg.output_dir.mkdir(parents=True, exist_ok=True)

    # 初始化进度和状态管理
    progress = ProgressTracker(verbose=verbose)
    resume_mgr = ResumeManager(cfg.output_dir)
    global _current_resume
    _current_resume = resume_mgr

    # ========== Phase 1: 抓取文章列表 ==========
    click.echo("\n阶段 1/2: 抓取文章列表...")
    progress.start_list_phase()

    all_articles: list[dict[str, Any]] = []
    try:
        if use_navigation:
            click.echo("正在通过文章导航发现文章（这可能较慢）...")
            article_iter = fetch_article_list_via_navigation(
                cfg.example_url, cfg, session.session,
            )
        else:
            article_iter = fetch_article_list_via_api(session, biz_value, cfg)

        for article in article_iter:
            all_articles.append(article)
            progress.update_list()

    except WeChatScraperError as e:
        click.echo(f"\n抓取失败: {e}", err=True)
        if not all_articles:
            sys.exit(1)

    progress.finish_list_phase(len(all_articles))
    click.echo(f"共发现 {len(all_articles)} 篇文章")

    if not all_articles:
        click.echo("未找到任何文章，请检查 URL 或 __biz 参数")
        sys.exit(1)

    # 初始化 resume 状态
    if cfg.resume and resume_mgr.is_resumable():
        click.echo("检测到未完成的抓取任务，将从中断处继续")
    else:
        resume_mgr.init_for_account(biz_value or cfg.example_url[:20])

    article_ids = [a.get("aid", "") for a in all_articles]
    resume_mgr.update_after_list_fetch(article_ids)

    if list_only:
        writer = OutputWriter(cfg)
        writer.write_metadata(all_articles)
        resume_mgr.mark_complete()
        click.echo(f"文章列表已保存至: {cfg.output_dir.resolve()}")
        return

    # ========== Phase 2: 下载文章内容 ==========
    click.echo("\n阶段 2/2: 下载文章内容...")

    if cfg.resume:
        remaining_ids = set(resume_mgr.get_remaining_ids())
        articles_to_download = [a for a in all_articles if a.get("aid") in remaining_ids]
    else:
        articles_to_download = all_articles

    if not articles_to_download:
        click.echo("所有文章已下载完毕")
        resume_mgr.mark_complete()
        return

    click.echo(f"需下载 {len(articles_to_download)} 篇文章")
    progress.start_download_phase(len(articles_to_download))

    extractor = ArticleContentExtractor(session)
    writer = OutputWriter(cfg)

    success_count = 0
    fail_count = 0

    for i, article in enumerate(articles_to_download, 1):
        aid = article.get("aid", "")
        title = article.get("title", "无标题")[:40]
        url = article.get("link", "")

        try:
            content = extractor.extract(url)
            writer.write_article(article, content)
            resume_mgr.mark_completed(aid)
            success_count += 1

            if verbose:
                click.echo(f"  [{i}/{len(articles_to_download)}] {title}")
            progress.update_download()

        except KeyboardInterrupt:
            raise
        except WeChatScraperError as e:
            logger.warning("下载失败 [%s]: %s", title, e)
            resume_mgr.mark_failed(aid)
            fail_count += 1
            progress.update_download()
        except Exception as e:
            logger.error("未知错误 [%s]: %s", title, e)
            resume_mgr.mark_failed(aid)
            fail_count += 1
            progress.update_download()

    progress.finish_download_phase()
    writer.write_metadata(all_articles)

    if fail_count == 0:
        resume_mgr.mark_complete()

    click.echo("\n" + "=" * 50)
    click.echo("抓取完成!")
    click.echo(f"  总计: {len(articles_to_download)} 篇")
    click.echo(f"  成功: {success_count} 篇")
    click.echo(f"  失败: {fail_count} 篇")
    click.echo(f"  输出目录: {cfg.output_dir.resolve()}")

    if fail_count > 0:
        click.echo("\n部分文章下载失败，下次运行将自动重试。")
