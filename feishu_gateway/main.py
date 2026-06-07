"""
飞书事件回调网关
接收飞书用户消息和卡片回调 → 写入待处理事件 → Claude Code 异步处理 → 回复
"""

import os
import sys
import json
from datetime import datetime
from pathlib import Path

# 添加 scripts 目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import httpx

from config import FEISHU_APP_ID, FEISHU_APP_SECRET, BASE_DIR, DATA_DIR

app = FastAPI(title="IR News Feishu Gateway")

# 待处理事件目录
EVENTS_DIR = os.path.join(DATA_DIR, "pending_events")
os.makedirs(EVENTS_DIR, exist_ok=True)

# 飞书 access token 缓存
_token_cache = {"token": "", "expires_at": 0}


async def get_tenant_access_token():
    """获取飞书 tenant_access_token"""
    now = datetime.now().timestamp()
    if _token_cache["token"] and now < _token_cache["expires_at"]:
        return _token_cache["token"]

    url = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json={
            "app_id": FEISHU_APP_ID,
            "app_secret": FEISHU_APP_SECRET,
        })
        data = resp.json()
        if data.get("code") != 0:
            raise Exception(f"获取飞书 token 失败: {data}")

        _token_cache["token"] = data["tenant_access_token"]
        _token_cache["expires_at"] = now + data.get("expire", 7200) - 300
        return _token_cache["token"]


async def reply_message(open_id, msg_type, content):
    """回复用户消息"""
    token = await get_tenant_access_token()
    url = "https://open.feishu.cn/open-apis/im/v1/messages"
    params = {"receive_id_type": "open_id"}
    body = {
        "receive_id": open_id,
        "msg_type": msg_type,
        "content": json.dumps(content),
    }
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            url, params=params, json=body,
            headers={"Authorization": f"Bearer {token}"}
        )
        return resp.json()


@app.get("/webhook")
async def webhook_verify(request: Request):
    """飞书事件订阅 URL 验证（首次配置时）"""
    params = request.query_params
    challenge = params.get("challenge", "")
    return JSONResponse({"challenge": challenge})


@app.post("/webhook")
async def webhook_event(request: Request):
    """处理飞书事件回调"""
    body = await request.json()
    event_type = body.get("header", {}).get("event_type", "")

    event = body.get("event", {})
    print(f"[webhook] 收到事件: {event_type}")

    if event_type == "im.message.receive_v1":
        # 用户发送消息
        msg_content = event.get("message", {}).get("content", "{}")
        try:
            content_obj = json.loads(msg_content)
            user_text = content_obj.get("text", "")
        except json.JSONDecodeError:
            user_text = msg_content

        sender_id = event.get("sender", {}).get("sender_id", {}).get("open_id", "")

        # 保存待处理事件
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        event_file = os.path.join(EVENTS_DIR, f"{timestamp}.json")
        with open(event_file, "w", encoding="utf-8") as f:
            json.dump({
                "type": "message",
                "sender_id": sender_id,
                "text": user_text,
                "raw_event": event,
                "received_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False)

        print(f"[webhook] 保存事件: {event_file}")
        return JSONResponse({})

    elif event_type == "card.action.trigger":
        # 卡片按钮点击
        action_value = event.get("action", {}).get("value", {})
        sender_id = event.get("operator", {}).get("operator_id", {}).get("open_id", "")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        event_file = os.path.join(EVENTS_DIR, f"{timestamp}.json")
        with open(event_file, "w", encoding="utf-8") as f:
            json.dump({
                "type": "card_action",
                "sender_id": sender_id,
                "action": action_value,
                "raw_event": event,
                "received_at": datetime.now().isoformat(),
            }, f, ensure_ascii=False)

        print(f"[webhook] 卡片事件: {event_file}")
        return JSONResponse({})

    return JSONResponse({})


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now().isoformat()}


@app.get("/pending")
async def list_pending():
    """列出待处理事件（供 Claude Code 轮询）"""
    events = []
    for fname in sorted(os.listdir(EVENTS_DIR)):
        if fname.endswith(".json"):
            fpath = os.path.join(EVENTS_DIR, fname)
            with open(fpath, "r", encoding="utf-8") as f:
                events.append(json.load(f))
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


if __name__ == "__main__":
    import uvicorn
    print("启动 IR News 飞书网关...")
    uvicorn.run(app, host="127.0.0.1", port=8765)
