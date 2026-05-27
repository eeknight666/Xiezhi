"""
獬豸项目 - WebSocket处理 (V2.0)
全双工通信：实时推送讨论流、状态变更、中断信号
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Dict, Set
import json

router = APIRouter()

# WebSocket连接管理
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, project_id: str):
        await websocket.accept()
        if project_id not in self.active_connections:
            self.active_connections[project_id] = set()
        self.active_connections[project_id].add(websocket)

    def disconnect(self, websocket: WebSocket, project_id: str):
        if project_id in self.active_connections:
            self.active_connections[project_id].discard(websocket)
            if not self.active_connections[project_id]:
                del self.active_connections[project_id]

    async def broadcast(self, project_id: str, message: dict):
        """向项目的所有连接广播消息"""
        if project_id in self.active_connections:
            dead = set()
            for connection in self.active_connections[project_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    dead.add(connection)
            for conn in dead:
                self.active_connections[project_id].discard(conn)

manager = ConnectionManager()

@router.websocket("/ws/projects/{project_id}")
async def websocket_endpoint(websocket: WebSocket, project_id: str):
    """WebSocket端点 - 全双工通信，支持实时讨论流和用户干预"""
    await manager.connect(websocket, project_id)
    try:
        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                msg_type = message.get("type")

                if msg_type == "user_intervention":
                    await manager.broadcast(project_id, {
                        "type": "user_intervention",
                        "content": message.get("content"),
                        "action": message.get("action"),
                        "unit_id": message.get("unit_id")
                    })

                elif msg_type == "user_input":
                    # 用户输入：转发给工作流引擎处理
                    content = message.get("content", "")
                    action = message.get("action", "user_guidance")
                    unit_id = message.get("unit_id")

                    # 广播用户消息到前端（包含action字段用于mode判断）
                    await manager.broadcast(project_id, {
                        "type": "user_intervention",
                        "content": content,
                        "action": action,
                        "unit_id": unit_id
                    })

                    # 通知工作流引擎有用户输入
                    from graph import submit_user_input
                    submit_user_input(project_id, content, action)

                elif msg_type == "ping":
                    await websocket.send_json({"type": "pong"})

            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON"})
    except WebSocketDisconnect:
        manager.disconnect(websocket, project_id)
    except Exception as e:
        print(f"WebSocket error: {e}")
        manager.disconnect(websocket, project_id)

# 供后端其他模块调用的广播函数
async def broadcast_stream_token(project_id: str, token: str, role: str, provider_name: str, unit_id: str = None):
    """广播流式Token"""
    msg = {
        "type": "STREAM_TOKEN",
        "token": token,
        "role": role,
        "provider_name": provider_name
    }
    if unit_id:
        msg["unit_id"] = unit_id
    await manager.broadcast(project_id, msg)

async def broadcast_stream_complete(project_id: str, role: str, provider_name: str, unit_id: str = None):
    """广播流式输出完成"""
    msg = {
        "type": "STREAM_COMPLETE",
        "role": role,
        "provider_name": provider_name
    }
    if unit_id:
        msg["unit_id"] = unit_id
    await manager.broadcast(project_id, msg)

async def broadcast_state_change(project_id: str, unit_id: str, status: str):
    """广播状态变更"""
    await manager.broadcast(project_id, {
        "type": "STATE_CHANGE",
        "unit_id": unit_id,
        "status": status
    })

async def broadcast_intervention_required(project_id: str, unit_id: str, reason: str):
    """广播需要人类干预的信号"""
    await manager.broadcast(project_id, {
        "type": "INTERVENTION_REQUIRED",
        "unit_id": unit_id,
        "reason": reason
    })

async def broadcast_agent_thinking(project_id: str, role: str, provider_name: str):
    """广播Agent正在思考的状态"""
    await manager.broadcast(project_id, {
        "type": "AGENT_THINKING",
        "role": role,
        "provider_name": provider_name
    })

async def broadcast_phase_change(project_id: str, phase: str, message: str):
    """广播阶段变更"""
    await manager.broadcast(project_id, {
        "type": "PHASE_CHANGE",
        "phase": phase,
        "message": message
    })

async def broadcast_unit_created(project_id: str, unit: dict):
    """广播新讨论单元创建"""
    await manager.broadcast(project_id, {
        "type": "UNIT_CREATED",
        "unit": unit
    })

async def broadcast_document_generated(project_id: str, document: dict):
    """广播文档生成完成"""
    await manager.broadcast(project_id, {
        "type": "DOCUMENT_GENERATED",
        "document": document
    })

async def broadcast_project_completed(project_id: str):
    """广播项目完成"""
    await manager.broadcast(project_id, {
        "type": "PROJECT_COMPLETED"
    })

async def broadcast_stage_completed(project_id: str, stage: str, message: str):
    """广播阶段性完成，等待用户确认"""
    await manager.broadcast(project_id, {
        "type": "STAGE_COMPLETED",
        "stage": stage,
        "message": message
    })

async def broadcast_ai_call_failed(project_id: str, role: str, provider_name: str,
                                    unit_id: str, error: str):
    """广播 AI 调用最终失败，前端据此显示「重新分析 / 跳过」按钮。

    工作流此时正卡在 _wait_for_retry_signal，等用户决定继续或放弃。
    """
    msg = {
        "type": "AI_CALL_FAILED",
        "role": role,
        "provider_name": provider_name,
        "error": error
    }
    if unit_id:
        msg["unit_id"] = unit_id
    await manager.broadcast(project_id, msg)
