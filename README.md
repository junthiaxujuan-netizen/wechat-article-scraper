# WeChat Article Scraper - 微信公众号文章批量抓取工具

无需 Cookie，无需登录，批量下载公众号全部历史文章为 Markdown 格式。

## 功能特点

- **两种模式**：导航模式（无需 Cookie，推荐） + API 模式（需要 Cookie，速度更快）
- **自动遍历**：从任意一篇文章出发，自动回溯全部历史文章
- **断点续传**：按 Ctrl+C 中断后，下次运行自动从中断处继续
- **文章标题命名**：输出文件直接用文章标题命名，一目了然
- **Markdown 输出**：HTML → Markdown 转换，图片正常显示
- **请求限速**：默认 3 秒间隔 + 随机 jitter，降低被限流风险
- **SSL 兼容**：内置 Windows SSL 适配，解决连接微信服务器的常见问题

## 快速开始

```bash
# 1. 安装
pip install -e .

# 2. 抓取（只需一篇公众号文章链接）
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx"

# 3. 限制数量先测试
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx" --max-articles 5
```

**无需 Cookie，无需登录，不需要任何配置。** 只要有一篇公众号文章的链接即可。

## 安装

```bash
# 克隆项目
git clone https://github.com/your-username/wechat-article-scraper.git
cd wechat-article-scraper

# 安装依赖
pip install -e .
```

需要 Python 3.9 或更高版本。

## 使用方式

### 导航模式（推荐，无需 Cookie）

```bash
# 验证配置
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx" --dry-run

# 抓取全部文章
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx"

# 只抓前 20 篇
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx" --max-articles 20
```

### API 模式（需要 Cookie，速度更快）

```bash
# 导出 Cookie 后
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx" --cookies cookies.txt

# 强制使用 API 模式
python -m wechat_scraper -u "https://mp.weixin.qq.com/s/xxx" --cookies cookies.txt --use-api
```

### 更多参数

| 参数 | 说明 |
|------|------|
| `-u, --example-url TEXT` | 公众号文章 URL（必填） |
| `--biz TEXT` | 直接指定 `__biz` 参数 |
| `--cookies PATH` | Cookie 文件路径（API 模式用） |
| `--use-api` | 强制使用 API 模式 |
| `-c, --config FILE` | YAML 配置文件路径 |
| `-o, --output-dir PATH` | 输出目录（默认 `./output`） |
| `--delay FLOAT` | 请求间隔秒数（默认 3.0） |
| `--max-articles INTEGER` | 最大抓取文章数 |
| `--no-resume` | 禁用断点续传 |
| `--list-only` | 仅抓取列表，不下载正文 |
| `--dry-run` | 验证配置后退出 |
| `-v, --verbose` | 详细日志输出 |

## 输出结构

```
output/
├── metadata.json                    # 全部文章索引
└── articles/
    ├── 早起10年，分享我的早起5件套.md    # 用标题命名的文章
    ├── 感谢这些老师，教会了我比知识更重要的东西.md
    └── ...
```

每篇 Markdown 文件包含 YAML 头部：

```markdown
---
title: "文章标题"
author: "公众号名称"
date: 2025-09-21 17:58:28
url: https://mp.weixin.qq.com/s/xxx
---

# 文章标题

正文内容...
```

## 常见问题

**Q: 提示 "拒绝访问" 或 python.exe 被删除？**
A: 杀毒软件误删了 python.exe。将 Python 安装目录加入杀毒软件白名单，然后重新运行 Python 安装程序选择"修复"。

**Q: SSL 连接错误？**
A: 工具已内置 Windows SSL 兼容性适配。如仍有问题，检查网络或关闭 VPN。

**Q: 抓不到足够多的文章？**
A: 部分公众号的文章导航链可能不完整。换一篇更早的文章作为入口，或使用 API 模式。

**Q: 如何中断和恢复？**
A: 按 Ctrl+C 中断，状态自动保存。重新运行相同命令自动继续。

## 依赖

- Python >= 3.9
- requests, beautifulsoup4, markdownify, pyyaml, click, tqdm

## 许可证

MIT
