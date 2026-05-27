"""
獬豸 - 工作流辅助函数：AI调用（含重试）、Token记录、信号队列
"""

from typing import List, Dict
import asyncio
import httpx

from database import SessionLocal
from models import TokenUsage, DiscussionLog
from ai_providers import AIProviderFactory
from api.websocket import broadcast_stream_token, broadcast_stream_complete, broadcast_ai_call_failed

# ==================== 常量 ====================

MAX_AUTO_RETRIES = 3
RETRY_BACKOFF = [1, 2, 4]
MAX_SINGLE_MESSAGE_LEN = 5000

_RETRIABLE_EXCEPTIONS = (
    httpx.TimeoutException,
    httpx.NetworkError,
    httpx.RemoteProtocolError,
    asyncio.TimeoutError,
    ConnectionError,
)

# ==================== 工具函数 ====================


def _cap(text: str, max_len: int = MAX_SINGLE_MESSAGE_LEN) -> str:
    """安全截断"""
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[:max_len] + "\n...(内容过长已截断)"


def _is_retriable_http_status(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or 500 <= code < 600
    return False


def get_ai_provider(provider_config: Dict):
    provider_type = provider_config["provider_type"]
    provider_name = provider_config["provider_name"]
    config = provider_config.get("config", {})
    return AIProviderFactory.create(provider_type, provider_name, config)


def record_token_usage(project_id: str, provider_id: str, provider_name: str,
                       prompt_tokens: int, completion_tokens: int, operation_type: str):
    db = SessionLocal()
    try:
        usage = TokenUsage(
            project_id=project_id, provider_id=provider_id, provider_name=provider_name,
            prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens, operation_type=operation_type
        )
        db.add(usage)
        db.commit()
    finally:
        db.close()


def save_discussion_log(db, unit_id: str, provider_id: str, role_name: str,
                        content: str, prompt_tokens: int = 0, completion_tokens: int = 0):
    log = DiscussionLog(
        unit_id=unit_id, provider_id=provider_id, role_name=role_name,
        content=content, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens
    )
    db.add(log)
    return log


# ==================== AI 调用（含重试） ====================


async def call_ai(provider_config: Dict, messages: List[Dict], stream: bool = True,
                  project_id: str = None, role: str = "Leader") -> str:
    """调用AI，失败自动重试，可选等待用户决策"""
    while True:
        last_error = None
        for attempt in range(MAX_AUTO_RETRIES):
            provider = get_ai_provider(provider_config)
            try:
                if stream:
                    response = ""
                    async for chunk in provider.stream_chat(messages):
                        response += chunk
                    return response
                return await provider.chat(messages)
            except Exception as e:
                last_error = e
                retriable = isinstance(e, _RETRIABLE_EXCEPTIONS) or _is_retriable_http_status(e)
                if retriable and attempt < MAX_AUTO_RETRIES - 1:
                    delay = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                    print(f"[INFO] AI调用失败({type(e).__name__}: {str(e)[:80]})，"
                          f"{delay}s 后自动重试 ({attempt + 2}/{MAX_AUTO_RETRIES})")
                    await asyncio.sleep(delay)
                    continue
                if not retriable:
                    print(f"[WARNING] AI调用非瞬态错误: {type(e).__name__}: {str(e)[:120]}")
                else:
                    print(f"[WARNING] AI调用 {MAX_AUTO_RETRIES} 次重试均失败: {str(e)[:120]}")
                break

        if not project_id:
            return ""
        error_brief = f"{type(last_error).__name__}: {str(last_error)[:200]}"
        await broadcast_ai_call_failed(project_id, role, provider_config.get("provider_name", ""), None, error_brief)
        choice = await _wait_for_retry_signal(project_id)
        if choice == "retry":
            continue
        return ""


async def stream_ai(project_id: str, provider_config: Dict, messages: List[Dict],
                    role: str, unit_id: str = None) -> str:
    """调用AI并流式广播到前端"""
    provider_name = provider_config["provider_name"]
    while True:
        last_error = None
        for attempt in range(MAX_AUTO_RETRIES):
            provider = get_ai_provider(provider_config)
            response = ""
            try:
                async for chunk in provider.stream_chat(messages):
                    response += chunk
                    await broadcast_stream_token(project_id, chunk, role, provider_name, unit_id)
                await broadcast_stream_complete(project_id, role, provider_name, unit_id)
                return response
            except Exception as e:
                last_error = e
                retriable = isinstance(e, _RETRIABLE_EXCEPTIONS) or _is_retriable_http_status(e)
                if retriable and attempt < MAX_AUTO_RETRIES - 1:
                    delay = RETRY_BACKOFF[min(attempt, len(RETRY_BACKOFF) - 1)]
                    print(f"[INFO] AI流式调用失败({type(e).__name__}: {str(e)[:80]})，"
                          f"{delay}s 后自动重试 ({attempt + 2}/{MAX_AUTO_RETRIES})")
                    await asyncio.sleep(delay)
                    continue
                if not retriable:
                    print(f"[WARNING] AI流式调用非瞬态错误: {type(e).__name__}: {str(e)[:120]}")
                else:
                    print(f"[WARNING] AI流式调用 {MAX_AUTO_RETRIES} 次重试均失败: {str(e)[:120]}")
                break

        await broadcast_stream_complete(project_id, role, provider_name, unit_id)
        error_brief = f"{type(last_error).__name__}: {str(last_error)[:200]}"
        await broadcast_ai_call_failed(project_id, role, provider_name, unit_id, error_brief)
        choice = await _wait_for_retry_signal(project_id)
        if choice == "retry":
            continue
        return ""


# ==================== 信号队列 ====================

_signal_queues: Dict[str, asyncio.Queue] = {}


def _get_queue(project_id: str) -> asyncio.Queue:
    if project_id not in _signal_queues:
        _signal_queues[project_id] = asyncio.Queue()
    return _signal_queues[project_id]


async def _wait_for_signal(project_id: str, signal_type: str = None) -> Dict:
    queue = _get_queue(project_id)
    while True:
        signal = await queue.get()
        if signal_type is None or signal.get("type") == signal_type:
            return signal
        await queue.put(signal)
        await asyncio.sleep(0.01)


async def _wait_for_resume(project_id: str):
    await _wait_for_signal(project_id, "resume")


def _drain_stale_signals(project_id: str):
    queue = _get_queue(project_id)
    drained = 0
    while not queue.empty():
        try:
            queue.get_nowait()
            drained += 1
        except asyncio.QueueEmpty:
            break
    if drained:
        print(f"[{project_id}] 清除 {drained} 个残留信号")


async def _wait_for_retry_signal(project_id: str) -> str:
    queue = _get_queue(project_id)
    while True:
        signal = await queue.get()
        if signal.get("type") in ("retry", "skip"):
            return signal["type"]
        await queue.put(signal)
        await asyncio.sleep(0.01)


def submit_user_input(project_id: str, content: str, action: str = "user_guidance"):
    _get_queue(project_id).put_nowait({"type": "user_input", "content": content, "action": action})


def submit_resume_signal(project_id: str):
    _get_queue(project_id).put_nowait({"type": "resume"})


def submit_retry_signal(project_id: str):
    _get_queue(project_id).put_nowait({"type": "retry"})


def submit_skip_signal(project_id: str):
    _get_queue(project_id).put_nowait({"type": "skip"})


def submit_requirement_feedback(project_id: str, feedback: str):
    submit_user_input(project_id, feedback, "requirement")


def trigger_resume(project_id: str):
    submit_resume_signal(project_id)
    return True
