"""IR News 工具函数"""

import os
import re
from datetime import date


def detect_language(text):
    """
    检测文本语言。返回 'zh'（中文）或 'en'（英文）等。
    简单策略：中文字符占比超过 15% 则判定为中文。
    """
    if not text or not text.strip():
        return "zh"
    chinese_chars = len(re.findall(r'[一-鿿]', text))
    total_chars = len(text.replace(" ", "").replace("\n", ""))
    if total_chars == 0:
        return "zh"
    return "zh" if chinese_chars / total_chars > 0.15 else "en"


def sanitize_filename(name):
    """去除文件名中的非法字符"""
    return re.sub(r'[<>:"/\\|?*]', '', name)


def get_date_dir():
    """获取今天的日期目录名，如 '2026-06-07'"""
    return date.today().isoformat()


def save_article_markdown(base_dir, date_str, category, articles):
    """
    将文章列表保存为 Markdown 文件。

    Args:
        base_dir: articles 目录根路径
        date_str: 日期字符串，如 "2026-06-07"
        category: 分类，如 "stocks" / "oil" / "soe"
        articles: list of dict, 每个 dict 含 title/source/url/summary/translation/source_grade/confidence

    Returns:
        保存的文件路径
    """
    category_names = {"stocks": "股市", "oil": "油价", "soe": "央企"}
    cat_name = category_names.get(category, category)

    dir_path = os.path.join(base_dir, date_str)
    os.makedirs(dir_path, exist_ok=True)

    filepath = os.path.join(dir_path, f"{cat_name}.md")

    lines = [f"# {cat_name} — {date_str}", "", f"## 中文摘要（AI 生成）", ""]
    for i, art in enumerate(articles, 1):
        conf_icon = {"high": "✅", "medium": "⚠️", "low": "❌"}.get(art.get("confidence"), "❓")
        lines.append(f"{i}. {conf_icon} **{art.get('title', '')}**")
        if art.get("summary"):
            lines.append(f"   {art['summary']}")
        lines.append(f"   — 来源：{art.get('source', '')} [{art.get('source_grade', '?')}级]")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 中文新闻（原文 / 翻译）")
    lines.append("")

    for i, art in enumerate(articles, 1):
        lines.append(f"### {i}. {art.get('source', '')}：{art.get('title', '')}")
        if art.get("translation"):
            lines.append(f"> 翻译：{art['translation']}")
        if art.get("summary"):
            lines.append(f"{art['summary']}")
        lines.append("")
        lines.append(f"来源链接：{art.get('url', '')}")
        lines.append("")

    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return filepath


def format_market_summary(snapshots):
    """
    将行情快照列表格式化为人类可读的中文摘要。
    """
    if not snapshots:
        return "暂无行情数据"

    parts = []
    for s in snapshots:
        direction = "涨" if s["change_pct"] >= 0 else "跌"
        parts.append(
            f"{s['index_name']}收于 {s['close_price']:,.0f} 点，"
            f"{direction} {abs(s['change_pct']):.1f}%"
        )
    return "；".join(parts)
