"""
飞书事件回调网关（WebSocket 长连接模式）
接收飞书用户消息 → 写入待处理事件 → Claude Code 异步处理 → 回复

启动方式：python feishu_gateway/main.py
"""

import os
import sys
import json
import threading
from datetime import datetime
from pathlib import Path

# 添加 scripts 目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import lark_oapi as lark
import httpx

from config import FEISHU_APP_ID, FEISHU_APP_SECRET, DATA_DIR

# 待处理事件目录
EVENTS_DIR = os.path.join(DATA_DIR, "pending_events")
os.makedirs(EVENTS_DIR, exist_ok=True)

# 用户会话缓存：记录用户最近一次查询的文章ID列表，用于「展开 N」指令
_user_article_cache: dict = {}  # open_id → [article_id, ...]

# 飞书 access token 缓存
_token_cache = {"token": "", "expires_at": 0}


def get_tenant_access_token():
    """获取飞书 tenant_access_token（同步版本）"""
    now = datetime.now().timestamp()
    if _token_cache["token"] and now < _token_cache["expires_at"]:
        return _token_cache["token"]

    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    resp = httpx.post(url, json={
        "app_id": FEISHU_APP_ID,
        "app_secret": FEISHU_APP_SECRET,
    })
    data = resp.json()
    if data.get("code") != 0:
        raise Exception(f"获取飞书 token 失败: {data}")

    _token_cache["token"] = data["tenant_access_token"]
    _token_cache["expires_at"] = now + data.get("expire", 7200) - 300
    return _token_cache["token"]


def reply_message(open_id, msg_type, content_json_str):
    """回复用户消息（同步版本，供 Claude Code 调用）"""
    token = get_tenant_access_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    params = {"receive_id_type": "open_id"}
    body = {
        "receive_id": open_id,
        "msg_type": msg_type,
        "content": content_json_str,
    }
    resp = httpx.post(
        url, params=params, json=body,
        headers={"Authorization": f"Bearer {token}"}
    )
    return resp.json()


def save_event(event_type, sender_id, text, raw_data):
    """将事件保存为 JSON 文件"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    event_file = os.path.join(EVENTS_DIR, f"{timestamp}.json")
    with open(event_file, "w", encoding="utf-8") as f:
        json.dump({
            "type": event_type,
            "sender_id": sender_id,
            "text": text,
            "received_at": datetime.now().isoformat(),
            "filename": f"{timestamp}.json",
        }, f, ensure_ascii=False, default=str)
    print(f"[gateway] 保存事件: {event_file}")
    return event_file


# ---- 内置查询处理（自动回复，无需 Claude Code） ----

def handle_action_query(action: str, open_id: str = "") -> str:
    """根据 action 查询数据库并返回格式化的回复文本"""
    import sqlite3
    from db import get_articles_by_category
    from config import DB_PATH

    cat_map = {
        "detail_stocks": ("stocks", "📈 全球股市"),
        "detail_oil": ("oil", "🛢️ 国际油价"),
        "detail_soe": ("soe", "🏢 央企市值管理"),
    }
    cat_entry = cat_map.get(action)
    if not cat_entry:
        return f"❓ 未知操作: {action}"

    category, title = cat_entry
    try:
        articles = get_articles_by_category(DB_PATH, category, hours=48)
    except Exception as e:
        return f"❌ 数据库查询失败: {e}"

    # 行情数据
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        if category == "oil":
            snaps = conn.execute("SELECT * FROM oil_snapshots ORDER BY snapshot_date DESC LIMIT 2").fetchall()
        else:
            where = "1=1"
            if category == "stocks":
                where = "market IN ('ashare','us','hk')"
            snaps = conn.execute(f"SELECT * FROM market_snapshots WHERE {where} ORDER BY market, index_name").fetchall()
        conn.close()
    except Exception:
        snaps = []

    lines = [f"**{title}**", ""]

    # 行情
    if snaps:
        lines.append("**行情数据**")
        for s in snaps:
            if hasattr(s, 'keys'):
                d = {k: s[k] for k in s.keys()}
            else:
                continue
            name = d.get("index_name", d.get("contract", "?"))
            price = d.get("close_price", 0) or 0
            chg = d.get("change_pct", 0) or 0
            arrow = "📉" if chg < 0 else "📈"
            if isinstance(price, (int, float)):
                lines.append(f"{arrow} **{name}** {price:,.2f}  涨跌 {chg:+.2f}%")
            else:
                lines.append(f"{arrow} **{name}** {price}  涨跌 {chg:+.2f}%")
        lines.append("")

    # 新闻（按置信度排列，编号）
    high = [a for a in articles if a.get("confidence") == "high"]
    med = [a for a in articles if a.get("confidence") == "medium"]
    low = [a for a in articles if a.get("confidence") not in ("high", "medium")]
    sorted_articles = high + med + low

    # 缓存该用户的文章列表，供后续「展开 N」使用
    _user_article_cache[open_id] = [a.get("id") for a in sorted_articles]

    lines.append(f"**关键新闻**（共{len(sorted_articles)}篇）")
    shown = 0
    for i, a in enumerate(sorted_articles):
        if shown >= 8:
            lines.append(f"…还有 {len(sorted_articles)-8} 篇，回复「更多」查看")
            break
        icon = "✅" if a.get("confidence") == "high" else ("⚠️" if a.get("confidence") == "medium" else "⏳")
        title_text = (a.get("title") or "")[:80]
        url = a.get("url", "")
        url_hint = f" [🔗]({url})" if url else ""
        lines.append(f"**{shown+1}.** {icon} {title_text}{url_hint}")
        shown += 1

    lines.append("")
    lines.append("💡 回复 **展开 N** 阅读全文 | **搜索 关键词** 深度查询")
    return "\n".join(lines)


def _expand_article(open_id: str, idx: int):
    """展开指定编号的文章，返回全文"""
    try:
        import sqlite3
        from config import DB_PATH
        article_ids = _user_article_cache.get(open_id, [])
        if idx < 0 or idx >= len(article_ids):
            reply_message(open_id, "text", json.dumps({"text": f"❌ 编号超出范围（共 {len(article_ids)} 篇）"}))
            return
        article_id = article_ids[idx]
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone()
        conn.close()
        if not row:
            reply_message(open_id, "text", json.dumps({"text": "❌ 文章未找到"}))
            return

        title = row["title"] or "无标题"
        source = row["source"] or "未知"
        url = row["url"] or ""
        grade = row["source_grade"] or "?"
        confidence = row["confidence"] or "?"
        grade_icon = {"A": "✅", "B": "✅", "C": "⚠️"}.get(grade, "⚠️")

        lines = [
            f"**{grade_icon} {title}**",
            "",
            f"📰 来源：{source} | 可信度：{grade}级 ({confidence})",
        ]
        if url:
            lines.append(f"🔗 {url}")
        lines.append("")

        # 正文 (sqlite3.Row 不支持 .get()，用索引访问)
        try:
            raw_text = row["raw_text"] or ""
        except (KeyError, IndexError):
            raw_text = ""
        try:
            translation = row["translation"] or ""
        except (KeyError, IndexError):
            translation = ""

        if translation:
            lines.append(translation[:1500])
        elif raw_text:
            import re
            clean = re.sub(r'<[^>]+>', '', raw_text)[:1500]
            if len(clean) > 300:
                lines.append(clean)
            else:
                lines.append(f"📄 **内容摘要**：{clean}")
                lines.append("")
                if url:
                    lines.append(f"⚠️ 该来源可能需付费登录查看全文：[打开原文]({url})")
        else:
            lines.append("⚠️ 全文无法获取")
            if url:
                lines.append(f"可能需要登录查看：[打开原文]({url})")

        lines.append("")
        lines.append(f"💬 回复 **链接 {idx+1}** 快速获取URL")
        reply_message(open_id, "text", json.dumps({"text": "\n".join(lines)}))
    except Exception as e:
        reply_message(open_id, "text", json.dumps({"text": f"❌ 展开失败: {e}"}))


def _send_article_link(open_id: str, idx: int):
    """发送指定文章的链接"""
    article_ids = _user_article_cache.get(open_id, [])
    if idx < 0 or idx >= len(article_ids):
        reply_message(open_id, "text", json.dumps({"text": f"❌ 编号超出范围（共 {len(article_ids)} 篇）"}))
        return
    try:
        import sqlite3
        from config import DB_PATH
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT title, url FROM articles WHERE id=?", (article_ids[idx],)).fetchone()
        conn.close()
        if row and row["url"]:
            reply_message(open_id, "text", json.dumps({"text": f"🔗 {(row['title'] or '')[:80]}\n{row['url']}"}))
        else:
            reply_message(open_id, "text", json.dumps({"text": "❌ 该文章无可用链接"}))
    except Exception as e:
        reply_message(open_id, "text", json.dumps({"text": f"❌ 获取链接失败: {e}"}))


def _show_more_articles(open_id: str):
    """显示下一批文章（9-16）"""
    reply_message(open_id, "text", json.dumps({"text": "🔄 此功能开发中，建议使用「搜索 关键词」缩小范围"}))


def handle_text_message(open_id: str, text: str) -> bool:
    """处理文字消息。如果是已知关键词则自动回复，返回 True；
    否则返回 False 表示需要 Claude Code 处理。"""
    text_stripped = text.strip().lower()

    # 关键词映射
    kw_map = {
        "股市": "detail_stocks",
        "油价": "detail_oil",
        "原油": "detail_oil",
        "央企": "detail_soe",
        "国企": "detail_soe",
    }

    handler = kw_map.get(text_stripped)
    if handler:
        print(f"[gateway] 自动处理关键词: {text_stripped}")
        try:
            reply_text = handle_action_query(handler, open_id)
            reply_message(open_id, "text", json.dumps({"text": reply_text}))
        except Exception as e:
            print(f"[gateway] 自动回复失败: {e}")
        return True

    # 搜索指令
    if text_stripped.startswith("搜索 ") or text_stripped.startswith("search "):
        keyword = text_stripped.replace("搜索 ", "").replace("search ", "").strip()
        print(f"[gateway] 搜索请求: {keyword}")
        try:
            import sqlite3
            from config import DB_PATH
            conn = sqlite3.connect(DB_PATH)
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM articles WHERE title LIKE ? OR summary LIKE ? ORDER BY source_grade, published_at DESC LIMIT 8",
                (f"%{keyword}%", f"%{keyword}%")
            ).fetchall()
            conn.close()
            if rows:
                # 缓存搜索结果
                _user_article_cache[open_id] = [r["id"] for r in rows]
                lines = [f"**🔍 搜索「{keyword}」结果**", ""]
                for i, r in enumerate(rows):
                    grade_icon = {"A":"✅","B":"✅","C":"⚠️"}.get(r["source_grade"], "⚠️")
                    url = r.get("url", "")
                    url_hint = f" [🔗]({url})" if url else ""
                    lines.append(f"**{i+1}.** {grade_icon} {(r['title'] or '')[:80]}{url_hint}")
                lines.append("")
                lines.append("💡 回复 **展开 N** 阅读全文")
            else:
                lines = [f"🔍 本地知识库中未找到「{keyword}」相关内容", "", "💬 建议换个关键词试试，或等待每日更新"]
            reply_message(open_id, "text", json.dumps({"text": "\n".join(lines)}))
        except Exception as e:
            reply_message(open_id, "text", json.dumps({"text": f"❌ 搜索失败: {e}"}))
        return True

    # 展开指令: 展开 N / 详情 N
    import re
    expand_match = re.match(r'^(展开|详情|阅读)\s*(\d+)$', text_stripped)
    if expand_match:
        idx = int(expand_match.group(2)) - 1
        _expand_article(open_id, idx)
        return True

    # 链接指令: 链接 N
    link_match = re.match(r'^链接\s*(\d+)$', text_stripped)
    if link_match:
        idx = int(link_match.group(1)) - 1
        _send_article_link(open_id, idx)
        return True

    # 更多
    if text_stripped == "更多":
        _show_more_articles(open_id)
        return True

    return False


# ---- WebSocket 事件处理 ----

def on_im_message_receive_v1(data: lark.im.v1.P2ImMessageReceiveV1) -> None:
    """处理用户消息事件"""
    msg_type = data.event.message.message_type
    sender_id = data.event.sender.sender_id.open_id
    chat_id = data.event.message.chat_id
    message_id = data.event.message.message_id

    # 提取消息文本
    content_str = data.event.message.content or "{}"
    try:
        content_obj = json.loads(content_str)
        user_text = content_obj.get("text", "")
    except json.JSONDecodeError:
        user_text = content_str

    print(f"[gateway] 收到消息 | sender: {sender_id} | text: {user_text[:100]}")

    # 尝试自动处理已知关键词
    if handle_text_message(sender_id, user_text):
        return

    # 复杂问题 → 保存事件等待 Claude Code 处理
    save_event("message", sender_id, user_text, {
        "msg_type": msg_type,
        "chat_id": chat_id,
        "message_id": message_id,
    })
    # 告知用户需要等待
    reply_message(sender_id, "text", json.dumps({"text": "🤔 已收到你的问题，请稍候..."}))


def on_card_action_trigger(data: lark.card.v1.P2CardActionTrigger) -> None:
    """处理卡片按钮点击事件 —— 直接查询数据库并回复"""
    action_value = data.event.action.value or {}
    open_id = data.event.operator.open_id or ""

    # action_value 是 JSON 对象 (dict)
    action = action_value.get("action", "") if isinstance(action_value, dict) else str(action_value)

    print(f"[gateway] 卡片按钮 | user: {open_id} | action: {action}")

    # 直接处理并回复
    try:
        text = handle_action_query(action, open_id)
        reply_message(open_id, "text", json.dumps({"text": text}))
        print(f"[gateway] 已自动回复 {action}")
    except Exception as e:
        print(f"[gateway] 自动回复失败: {e}")
        reply_message(open_id, "text", json.dumps({"text": "❌ 查询出错，请稍后重试"}))


def build_event_handler():
    """构建飞书事件处理器"""
    return (
        lark.EventDispatcherHandler.builder("", "")  # 长连接模式无需加密参数
        .register_p2_im_message_receive_v1(on_im_message_receive_v1)
        .register_p2_card_action_trigger(on_card_action_trigger)
        .build()
    )


# ---- HTTP API（供 Claude Code 轮询和操作） ----

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI(title="IR News Gateway API")


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now().isoformat(), "mode": "websocket"}


@app.get("/pending")
async def list_pending():
    """列出待处理事件"""
    events = []
    try:
        for fname in sorted(os.listdir(EVENTS_DIR)):
            if fname.endswith(".json"):
                fpath = os.path.join(EVENTS_DIR, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    events.append(json.load(f))
    except FileNotFoundError:
        pass
    return {"count": len(events), "events": events}


@app.post("/process")
async def mark_processed(request: Request):
    """标记事件已处理"""
    body = await request.json()
    filename = body.get("filename", "")
    fpath = os.path.join(EVENTS_DIR, filename)
    if os.path.exists(fpath):
        os.remove(fpath)
        return {"status": "removed"}
    return {"status": "not_found"}


@app.post("/reply")
async def send_reply(request: Request):
    """发送回复消息（供 Claude Code 调用）"""
    body = await request.json()
    open_id = body.get("open_id", "")
    msg_type = body.get("msg_type", "text")
    content = body.get("content", "")
    result = reply_message(open_id, msg_type, content)
    return result


# ---- 主入口 ----

def start_websocket_client():
    """在独立线程中启动飞书 WebSocket 客户端"""
    print("[gateway] 正在启动飞书 WebSocket 客户端...")
    event_handler = build_event_handler()
    ws_client = lark.ws.Client(
        FEISHU_APP_ID,
        FEISHU_APP_SECRET,
        event_handler=event_handler,
        log_level=lark.LogLevel.INFO,
    )
    ws_client.start()


if __name__ == "__main__":
    import uvicorn

    print("=" * 50)
    print("IR News 飞书网关 (WebSocket 长连接模式)")
    print(f"App ID: {FEISHU_APP_ID[:10]}...")
    print("=" * 50)

    # 在后台线程启动 WebSocket 客户端
    ws_thread = threading.Thread(target=start_websocket_client, daemon=True)
    ws_thread.start()

    # 在主线程启动 HTTP API 服务
    print("[gateway] HTTP API 服务: http://127.0.0.1:8765")
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="info")
