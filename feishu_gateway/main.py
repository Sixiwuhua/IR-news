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

    # 保存事件
    save_event("message", sender_id, user_text, {
        "msg_type": msg_type,
        "chat_id": chat_id,
        "message_id": message_id,
    })


def build_event_handler():
    """构建飞书事件处理器"""
    return (
        lark.EventDispatcherHandler.builder("", "")  # 长连接模式无需加密参数
        .register_p2_im_message_receive_v1(on_im_message_receive_v1)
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
